#ifndef WALLET_H
#define WALLET_H

// wallet.h - Digital Wallet Transaction History and Fraud Window
// Advanced Data Structures - Learning Group 03
// This header holds the data structures and the WalletAnalyzer class.
// Money is always stored as integer cents (12345 means 123.45).

#include <iostream>
#include <vector>
#include <string>
#include <algorithm>
using namespace std;

typedef long long ll;

const int ACCOUNT_BUCKETS = 200003;     // prime, about 2 x 100,000 accounts
const int ID_BUCKETS = 2000003;         // prime, about 2 x 1,000,000 transactions
const ll MAX_AMOUNT = 1000000000000LL;  // 10^12 cents per transaction
const ll VERY_OLD = -4000000000000000000LL;

enum TxType { DEPOSIT, WITHDRAW, TRANSFER };

enum Status {
    ACCEPTED, DUPLICATE, LATE, INVALID_AMOUNT, INVALID_TRANSFER,
    UNKNOWN_ACCOUNT, INSUFFICIENT_FUNDS, ACCOUNT_LIMIT
};

string statusName(Status s) {
    switch (s) {
        case ACCEPTED: return "ACCEPTED";
        case DUPLICATE: return "DUPLICATE";
        case LATE: return "LATE";
        case INVALID_AMOUNT: return "INVALID_AMOUNT";
        case INVALID_TRANSFER: return "INVALID_TRANSFER";
        case UNKNOWN_ACCOUNT: return "UNKNOWN_ACCOUNT";
        case INSUFFICIENT_FUNDS: return "INSUFFICIENT_FUNDS";
        default: return "ACCOUNT_LIMIT";
    }
}

// 12345 -> "123.45", -5 -> "-0.05" (integer arithmetic only)
string money(ll cents) {
    string sign = "";
    if (cents < 0) { sign = "-"; cents = -cents; }
    ll whole = cents / 100;
    ll part = cents % 100;
    string text = sign + to_string(whole) + ".";
    if (part < 10) text += "0";
    text += to_string(part);
    return text;
}

// ---------------------------------------------------------------------------
// Data structures
// ---------------------------------------------------------------------------
struct Account;

struct Transaction {              // one record in the ledger (time order)
    ll id;
    ll ts;                        // timestamp in seconds
    ll amount;                    // cents, always > 0
    Account* from;                // NULL for a deposit
    Account* to;                  // NULL for a withdrawal
    TxType type;
};

struct HistoryNode {              // linked list of one account's history
    int txIndex;                  // position in the ledger
    HistoryNode* next;            // next older transaction
};

struct WindowNode {               // queue of one account's outflows in the window
    ll ts;
    ll amount;
    WindowNode* next;
};

struct Account {
    ll id;
    ll balance;
    HistoryNode* historyHead;     // newest transaction first
    WindowNode* winFront;         // oldest outflow still in the window
    WindowNode* winBack;          // newest outflow
    ll outCount;                  // outflows inside the window
    ll outSum;                    // their total in cents
    bool flagged;                 // already alerted and not yet cooled down
    Account* nextInBucket;        // chain inside the hash table
};

struct IdNode {                   // chain node of the duplicate-ID hash table
    ll id;
    IdNode* next;
};

struct Alert { ll txId; ll account; ll ts; ll count; ll sum; };
struct Window { ll count = 0; ll sum = 0; };
struct HistoryRow {
    ll txId;
    ll ts;
    TxType type;
    ll signedAmount;      // negative = money left this account
    bool hasPeer;         // true for transfers
    ll peerId;
};

struct Interval {
    bool found = false;
    ll sum = 0;
    int startPos = 0, endPos = 0;     // positions inside the sequence examined
    ll firstTxId = 0, lastTxId = 0;
    ll firstTs = 0, lastTs = 0;
};

struct TargetResult {
    int count = 0;
    Interval longest;
};

// ---------------------------------------------------------------------------
// The analyzer
// ---------------------------------------------------------------------------
class WalletAnalyzer {
private:
    ll windowSec;                 // window is (now - windowSec, now]
    int maxOutCount;              // alert if outflow count in window >= this
    ll maxOutSum;                 // or outflow sum in window >= this (cents)
    int maxAccounts;

    Account** accountTable;       // hash table: account id -> Account (chaining)
    IdNode** idTable;             // hash table of accepted transaction ids
    vector<Account*> allAccounts; // only used for totals and clean-up
    vector<Transaction> ledger;   // accepted transactions in time order
    vector<Alert> alertList;
    ll lastTs;                    // timestamp of the last accepted transaction

    int globalLeft;               // left pointer of the global window
    ll globalCount, globalSum;
    ll peakCount, peakTs;
    ll historyNodeCount;

    // ----- hashing -----
    int accountHash(ll id) { return (int)((unsigned long long)id % ACCOUNT_BUCKETS); }
    int idHash(ll id) { return (int)((unsigned long long)id % ID_BUCKETS); }

    Account* findAccount(ll id) {
        Account* cur = accountTable[accountHash(id)];
        while (cur != NULL) {
            if (cur->id == id) return cur;
            cur = cur->nextInBucket;
        }
        return NULL;
    }

    Account* createAccount(ll id) {
        Account* a = new Account;
        a->id = id;
        a->balance = 0;
        a->historyHead = NULL;
        a->winFront = NULL;
        a->winBack = NULL;
        a->outCount = 0;
        a->outSum = 0;
        a->flagged = false;
        int h = accountHash(id);
        a->nextInBucket = accountTable[h];     // insert at the front of the chain
        accountTable[h] = a;
        allAccounts.push_back(a);
        return a;
    }

    bool idSeen(ll id) {
        IdNode* cur = idTable[idHash(id)];
        while (cur != NULL) {
            if (cur->id == id) return true;
            cur = cur->next;
        }
        return false;
    }

    void addId(ll id) {
        IdNode* node = new IdNode;
        node->id = id;
        int h = idHash(id);
        node->next = idTable[h];
        idTable[h] = node;
    }

    // ----- sliding windows -----
    // Global window: left pointer moves over the ledger (two pointers).
    void expireGlobal(ll now) {
        while (globalLeft < (int)ledger.size() &&
               ledger[globalLeft].ts <= now - windowSec) {
            globalCount--;
            globalSum -= ledger[globalLeft].amount;
            globalLeft++;
        }
    }

    // Account window: remove outflows from the front of the queue when too old.
    void expireAccount(Account* a, ll now) {
        while (a->winFront != NULL && a->winFront->ts <= now - windowSec) {
            WindowNode* old = a->winFront;
            a->outCount--;
            a->outSum -= old->amount;
            a->winFront = old->next;
            if (a->winFront == NULL) a->winBack = NULL;
            delete old;
        }
    }

    void addOutflow(Account* a, ll ts, ll amount) {
        expireAccount(a, ts);
        WindowNode* node = new WindowNode;
        node->ts = ts;
        node->amount = amount;
        node->next = NULL;
        if (a->winBack == NULL) a->winFront = node;
        else a->winBack->next = node;
        a->winBack = node;
        a->outCount++;
        a->outSum += amount;
    }

    void addHistory(Account* a, int txIndex) {
        HistoryNode* node = new HistoryNode;
        node->txIndex = txIndex;
        node->next = a->historyHead;           // newest goes to the front
        a->historyHead = node;
        historyNodeCount++;
    }

    // alert only when the account becomes "hot" (rising edge)
    void checkFraud(Account* a, ll txId, ll ts) {
        bool hot = (a->outCount >= maxOutCount || a->outSum >= maxOutSum);
        if (hot && !a->flagged) {
            Alert al;
            al.txId = txId; al.account = a->id; al.ts = ts;
            al.count = a->outCount; al.sum = a->outSum;
            alertList.push_back(al);
        }
        a->flagged = hot;
    }

    // ----- helpers for Kadane and two pointers -----
    // flow > 0 for inflow, flow < 0 for outflow; oldest first.
    void getFlows(Account* a, vector<ll>& flow, vector<int>& txIndex) {
        HistoryNode* cur = a->historyHead;     // newest first
        while (cur != NULL) {
            Transaction& t = ledger[cur->txIndex];
            if (t.from == a) flow.push_back(-t.amount);
            else flow.push_back(t.amount);
            txIndex.push_back(cur->txIndex);
            cur = cur->next;
        }
        reverse(flow.begin(), flow.end());
        reverse(txIndex.begin(), txIndex.end());
    }

    Interval makeInterval(const vector<int>& txIndex, int start, int end, ll sum) {
        Interval r;
        r.found = true;
        r.sum = sum;
        r.startPos = start;
        r.endPos = end;
        r.firstTxId = ledger[txIndex[start]].id;
        r.lastTxId = ledger[txIndex[end]].id;
        r.firstTs = ledger[txIndex[start]].ts;
        r.lastTs = ledger[txIndex[end]].ts;
        return r;
    }

    // Kadane: best contiguous sum. Restart when the running sum is <= 0.
    Interval kadane(const vector<ll>& flow, const vector<int>& txIndex) {
        Interval none;
        if (flow.empty()) return none;
        ll cur = 0;
        int curStart = 0;
        ll best = flow[0];
        int bestStart = 0, bestEnd = 0;
        for (int i = 0; i < (int)flow.size(); i++) {
            if (i == 0 || cur <= 0) {
                cur = flow[i];
                curStart = i;
            } else {
                cur += flow[i];
            }
            if (cur > best) {                  // strictly greater: earliest wins ties
                best = cur;
                bestStart = curStart;
                bestEnd = i;
            }
        }
        return makeInterval(txIndex, bestStart, bestEnd, best);
    }

public:
    WalletAnalyzer(ll window = 60, int countLimit = 3, ll sumLimit = 500000,
                   int accountLimit = 100000) {
        windowSec = window;
        maxOutCount = countLimit;
        maxOutSum = sumLimit;
        maxAccounts = accountLimit;
        accountTable = new Account*[ACCOUNT_BUCKETS];
        for (int i = 0; i < ACCOUNT_BUCKETS; i++) accountTable[i] = NULL;
        idTable = new IdNode*[ID_BUCKETS];
        for (int i = 0; i < ID_BUCKETS; i++) idTable[i] = NULL;
        lastTs = VERY_OLD;
        globalLeft = 0;
        globalCount = 0; globalSum = 0;
        peakCount = 0; peakTs = 0;
        historyNodeCount = 0;
    }

    ~WalletAnalyzer() {
        for (int i = 0; i < (int)allAccounts.size(); i++) {
            Account* a = allAccounts[i];
            while (a->historyHead != NULL) {
                HistoryNode* n = a->historyHead;
                a->historyHead = n->next;
                delete n;
            }
            while (a->winFront != NULL) {
                WindowNode* n = a->winFront;
                a->winFront = n->next;
                delete n;
            }
            delete a;
        }
        for (int i = 0; i < ID_BUCKETS; i++) {
            while (idTable[i] != NULL) {
                IdNode* n = idTable[i];
                idTable[i] = n->next;
                delete n;
            }
        }
        delete[] accountTable;
        delete[] idTable;
    }

    // Order of checks: amount, self-transfer, duplicate id, late, accounts, funds,
    // account limit. A rejected transaction changes nothing at all.
    Status submit(ll id, ll ts, TxType type, ll fromId, ll toId, ll amount) {
        if (amount <= 0 || amount > MAX_AMOUNT) return INVALID_AMOUNT;
        if (type == TRANSFER && fromId == toId) return INVALID_TRANSFER;
        if (idSeen(id)) return DUPLICATE;
        if (ts < lastTs) return LATE;

        Account* from = NULL;
        Account* to = NULL;
        if (type != DEPOSIT) {
            from = findAccount(fromId);
            if (from == NULL) return UNKNOWN_ACCOUNT;
            if (from->balance < amount) return INSUFFICIENT_FUNDS;   // no overdraft
        }
        if (type != WITHDRAW) {
            to = findAccount(toId);
            if (to == NULL && (int)allAccounts.size() >= maxAccounts)
                return ACCOUNT_LIMIT;
        }

        // ---- all checks passed: apply the transaction ----
        if (type != WITHDRAW && to == NULL) to = createAccount(toId);

        Transaction t;
        t.id = id; t.ts = ts; t.amount = amount;
        t.from = from; t.to = to; t.type = type;
        int txIndex = (int)ledger.size();
        ledger.push_back(t);
        addId(id);
        lastTs = ts;

        if (from != NULL) from->balance -= amount;
        if (to != NULL) to->balance += amount;     // transfer = one atomic record

        globalCount++;
        globalSum += amount;
        expireGlobal(ts);
        if (globalCount > peakCount) { peakCount = globalCount; peakTs = ts; }

        if (from != NULL) {
            addHistory(from, txIndex);
            addOutflow(from, ts, amount);
        }
        if (to != NULL) addHistory(to, txIndex);
        if (from != NULL) checkFraud(from, id, ts);
        return ACCEPTED;
    }

    Status deposit(ll id, ll ts, ll account, ll cents) {
        return submit(id, ts, DEPOSIT, 0, account, cents);
    }
    Status withdraw(ll id, ll ts, ll account, ll cents) {
        return submit(id, ts, WITHDRAW, account, 0, cents);
    }
    Status transfer(ll id, ll ts, ll fromId, ll toId, ll cents) {
        return submit(id, ts, TRANSFER, fromId, toId, cents);
    }

    bool balance(ll id, ll& result) {
        Account* a = findAccount(id);
        if (a == NULL) return false;
        result = a->balance;
        return true;
    }

    // Window queries use max(now, last accepted time); pointers never move back.
    Window globalWindow(ll now) {
        if (now < lastTs) now = lastTs;
        expireGlobal(now);
        Window w;
        w.count = globalCount;
        w.sum = globalSum;
        return w;
    }

    bool accountWindow(ll id, ll now, Window& w) {
        Account* a = findAccount(id);
        if (a == NULL) return false;
        if (now < lastTs) now = lastTs;
        expireAccount(a, now);
        w.count = a->outCount;
        w.sum = a->outSum;
        return true;
    }

    // newest first: just follow the linked list from the head
    vector<HistoryRow> history(ll id, int maxRows) {
        vector<HistoryRow> rows;
        Account* a = findAccount(id);
        if (a == NULL) return rows;
        HistoryNode* cur = a->historyHead;
        while (cur != NULL && (int)rows.size() < maxRows) {
            Transaction& t = ledger[cur->txIndex];
            HistoryRow r;
            r.txId = t.id; r.ts = t.ts; r.type = t.type;
            Account* peer;
            if (t.from == a) { r.signedAmount = -t.amount; peer = t.to; }
            else { r.signedAmount = t.amount; peer = t.from; }
            r.hasPeer = (peer != NULL);
            r.peerId = (peer != NULL) ? peer->id : 0;
            rows.push_back(r);
            cur = cur->next;
        }
        return rows;
    }

    // Kadane on the signed flows: strongest run of net inflow
    Interval maxNetInflow(ll id) {
        Interval none;
        Account* a = findAccount(id);
        if (a == NULL) return none;
        vector<ll> flow;
        vector<int> txIndex;
        getFlows(a, flow, txIndex);
        return kadane(flow, txIndex);
    }

    // Kadane on the negated flows: largest consecutive net outflow
    Interval maxNetOutflow(ll id) {
        Interval none;
        Account* a = findAccount(id);
        if (a == NULL) return none;
        vector<ll> flow;
        vector<int> txIndex;
        getFlows(a, flow, txIndex);
        for (int i = 0; i < (int)flow.size(); i++) flow[i] = -flow[i];
        Interval r = kadane(flow, txIndex);
        if (!r.found || r.sum <= 0) return none;      // no net outflow at all
        return r;
    }

    // Two pointers: runs of consecutive outflows whose total is exactly target
    TargetResult outflowRunsWithSum(ll id, ll target) {
        TargetResult result;
        Account* a = findAccount(id);
        if (a == NULL || target <= 0) return result;
        vector<ll> flow;
        vector<int> txIndex;
        getFlows(a, flow, txIndex);
        vector<ll> amounts;                 // outflows only, all positive
        vector<int> amountTx;
        for (int i = 0; i < (int)flow.size(); i++) {
            if (flow[i] < 0) {
                amounts.push_back(-flow[i]);
                amountTx.push_back(txIndex[i]);
            }
        }
        int left = 0;
        ll sum = 0;
        int bestLen = 0, bestLeft = 0, bestRight = 0;
        for (int right = 0; right < (int)amounts.size(); right++) {
            sum += amounts[right];
            while (sum > target) {          // shrink from the left
                sum -= amounts[left];
                left++;
            }
            if (sum == target) {
                result.count++;
                int len = right - left + 1;
                if (len > bestLen) {
                    bestLen = len;
                    bestLeft = left;
                    bestRight = right;
                }
            }
        }
        if (result.count > 0)
            result.longest = makeInterval(amountTx, bestLeft, bestRight, target);
        return result;
    }

    // ----- information used by the tests -----
    const vector<Alert>& alerts() { return alertList; }
    int accountCount() { return (int)allAccounts.size(); }
    int ledgerSize() { return (int)ledger.size(); }
    ll historyNodes() { return historyNodeCount; }
    ll peakGlobalCount() { return peakCount; }
    ll peakGlobalTs() { return peakTs; }
    const Transaction& ledgerAt(int i) { return ledger[i]; }

    ll sumBalances() {
        ll total = 0;
        for (int i = 0; i < (int)allAccounts.size(); i++)
            total += allAccounts[i]->balance;
        return total;
    }
    bool anyNegative() {
        for (int i = 0; i < (int)allAccounts.size(); i++)
            if (allAccounts[i]->balance < 0) return true;
        return false;
    }
    // slow way (walk the whole history) used to double-check the fast window
    Window slowAccountWindow(ll id, ll now) {
        Window w;
        w.count = 0; w.sum = 0;
        Account* a = findAccount(id);
        if (a == NULL) return w;
        HistoryNode* cur = a->historyHead;
        while (cur != NULL) {
            Transaction& t = ledger[cur->txIndex];
            if (t.from == a && t.ts > now - windowSec && t.ts <= now) {
                w.count++;
                w.sum += t.amount;
            }
            cur = cur->next;
        }
        return w;
    }
};

#endif
