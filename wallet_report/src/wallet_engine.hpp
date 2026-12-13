// wallet_engine.hpp - Digital Wallet Transaction History and Fraud Window
// C++17. All money is stored as signed 64-bit integer cents.
#pragma once
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>

using i64 = long long;
using u64 = std::uint64_t;
using u32 = std::uint32_t;
static const u32 NIL = 0xFFFFFFFFu;  // "no index" sentinel

// ---------- 1. Hashing: open-addressing table, uint64 key -> uint32 value ----------
class HashIndex {
    std::vector<u64> keys_;
    std::vector<u32> vals_;  // NIL marks an empty slot
    std::size_t cap_, n_ = 0;
    static u64 mix(u64 x) {  // splitmix64 finaliser
        x += 0x9e3779b97f4a7c15ULL;
        x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL;
        x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL;
        return x ^ (x >> 31);
    }
    void grow() {
        std::vector<u64> ok;
        ok.swap(keys_);
        std::vector<u32> ov;
        ov.swap(vals_);
        cap_ *= 2;
        keys_.assign(cap_, 0);
        vals_.assign(cap_, NIL);
        n_ = 0;
        for (std::size_t i = 0; i < ov.size(); ++i)
            if (ov[i] != NIL) put(ok[i], ov[i]);
    }

public:
    explicit HashIndex(std::size_t expected = 16) {
        cap_ = 16;
        while (cap_ < expected * 2) cap_ <<= 1;  // load factor <= 0.5
        keys_.assign(cap_, 0);
        vals_.assign(cap_, NIL);
    }
    u32 find(u64 k) const {  // average O(1)
        std::size_t i = mix(k) & (cap_ - 1);
        while (vals_[i] != NIL) {
            if (keys_[i] == k) return vals_[i];
            i = (i + 1) & (cap_ - 1);
        }
        return NIL;
    }
    bool put(u64 k, u32 v) {  // false if key already present
        if ((n_ + 1) * 2 > cap_) grow();
        std::size_t i = mix(k) & (cap_ - 1);
        while (vals_[i] != NIL) {
            if (keys_[i] == k) return false;
            i = (i + 1) & (cap_ - 1);
        }
        keys_[i] = k;
        vals_[i] = v;
        ++n_;
        return true;
    }
    std::size_t size() const { return n_; }
};

// ---------- 2. Domain records ----------
enum class Type : std::uint8_t { DEPOSIT, WITHDRAW, TRANSFER };
enum class Status {
    ACCEPTED,
    DUPLICATE,
    LATE,
    INVALID_AMOUNT,
    INVALID_TRANSFER,
    UNKNOWN_ACCOUNT,
    INSUFFICIENT_FUNDS,
    ACCOUNT_LIMIT
};

inline const char* statusName(Status s) {
    static const char* n[] = {"ACCEPTED",           "DUPLICATE",        "LATE",
                              "INVALID_AMOUNT",     "INVALID_TRANSFER", "UNKNOWN_ACCOUNT",
                              "INSUFFICIENT_FUNDS", "ACCOUNT_LIMIT"};
    return n[(int)s];
}
inline std::string fmtCents(i64 c) {  // 12345 -> "123.45"
    char b[40];
    bool neg = c < 0;
    u64 a = neg ? (u64)(-c) : (u64)c;
    std::snprintf(b, sizeof b, "%s%llu.%02llu", neg ? "-" : "",
                  (unsigned long long)(a / 100), (unsigned long long)(a % 100));
    return b;
}

struct Tx {
    u64 id;
    i64 ts;
    i64 amount;
    u32 from, to;
    Type type;
};  // from/to: account index or NIL
struct Node {
    u32 tx, prev, next;
};  // doubly linked history node
struct Account {
    u64 ext;
    i64 balance = 0;
    u32 head = NIL, tail = NIL;    // oldest / newest history node
    u32 win = NIL;                 // oldest node still inside the window
    i64 outCount = 0, outSum = 0;  // outflows inside the window
    bool flagged = false;
};
struct Config {
    i64 windowSec = 60;           // window is the half-open interval (now-W, now]
    i64 maxOutCount = 3;          // alert if outflow count in window >= this
    i64 maxOutSumCents = 500000;  // ... or outflow sum in window >= this (5,000.00)
    u32 maxAccounts = 100000;
    i64 maxAmountCents = 1000000000000LL;  // 10^12 cents per transaction
};
struct Alert {
    u64 txId, account;
    i64 ts, count, sum;
};
struct Window {
    i64 count = 0, sum = 0;
};
struct HistRow {
    u64 txId;
    i64 ts;
    Type type;
    i64 signedAmount;
    bool hasPeer;
    u64 peer;
};
struct Interval {
    bool ok = false;
    i64 sum = 0;
    std::size_t l = 0, r = 0;
    u64 firstTx = 0, lastTx = 0;
    i64 firstTs = 0, lastTs = 0;
};
struct TargetResult {
    std::size_t count = 0;
    Interval longest;
};

class WalletAnalyzer {
    Config cfg_;
    HashIndex accIdx_, seen_;  // account lookup, duplicate-ID set
    std::vector<Account> acc_;
    std::vector<Tx> txs_;      // accepted ledger, time ordered
    std::vector<Node> nodes_;  // pool for all linked lists
    std::vector<Alert> alerts_;
    i64 lastTs_ = INT64_MIN;
    std::size_t gLo_ = 0;  // global window left pointer
    i64 gCount_ = 0, gSum_ = 0, peakCount_ = 0, peakTs_ = 0;

    u32 createAccount(u64 ext) {
        acc_.push_back(Account());
        acc_.back().ext = ext;
        u32 i = (u32)(acc_.size() - 1);
        accIdx_.put(ext, i);
        return i;
    }

    void expireGlobal(i64 now) {  // two pointers over the ledger
        while (gLo_ < txs_.size() && txs_[gLo_].ts <= now - cfg_.windowSec) {
            --gCount_;
            gSum_ -= txs_[gLo_].amount;
            ++gLo_;
        }
    }
    void expireAccount(u32 a, i64 now) {  // window pointer walks the linked list
        Account& A = acc_[a];
        while (A.win != NIL && txs_[nodes_[A.win].tx].ts <= now - cfg_.windowSec) {
            const Tx& t = txs_[nodes_[A.win].tx];
            if (t.from == a) {
                --A.outCount;
                A.outSum -= t.amount;
            }
            A.win = nodes_[A.win].next;
        }
    }
    void link(u32 a, u32 txIndex, i64 ts) {  // append to tail, update window
        Account& A = acc_[a];
        nodes_.push_back({txIndex, A.tail, NIL});
        u32 n = (u32)(nodes_.size() - 1);
        if (A.tail != NIL)
            nodes_[A.tail].next = n;
        else
            A.head = n;
        A.tail = n;
        if (A.win == NIL) A.win = n;
        expireAccount(a, ts);  // new node is never expired (W > 0)
        if (txs_[txIndex].from == a) {
            ++A.outCount;
            A.outSum += txs_[txIndex].amount;
        }
    }
    void checkFraud(u32 a, u64 txId, i64 ts) {  // rising-edge alert on outflow events
        Account& A = acc_[a];
        bool hot = A.outCount >= cfg_.maxOutCount || A.outSum >= cfg_.maxOutSumCents;
        if (hot && !A.flagged) alerts_.push_back({txId, A.ext, ts, A.outCount, A.outSum});
        A.flagged = hot;
    }
    // chronological signed flow of one account: inflow +, outflow -
    bool sequence(u64 ext, std::vector<i64>& flow, std::vector<u32>& txi) const {
        u32 a = accIdx_.find(ext);
        if (a == NIL) return false;
        for (u32 n = acc_[a].head; n != NIL; n = nodes_[n].next) {
            const Tx& t = txs_[nodes_[n].tx];
            flow.push_back(t.from == a ? -t.amount : t.amount);
            txi.push_back(nodes_[n].tx);
        }
        return true;
    }
    Interval makeInterval(const std::vector<u32>& txi, std::size_t l, std::size_t r,
                          i64 sum) const {
        Interval v;
        v.ok = true;
        v.sum = sum;
        v.l = l;
        v.r = r;
        v.firstTx = txs_[txi[l]].id;
        v.lastTx = txs_[txi[r]].id;
        v.firstTs = txs_[txi[l]].ts;
        v.lastTs = txs_[txi[r]].ts;
        return v;
    }
    // ---------- 3. Kadane: maximum contiguous sum, restart when the running sum <= 0
    // ----------
    static bool kadane(const std::vector<i64>& a, i64& best, std::size_t& bl,
                       std::size_t& br) {
        if (a.empty()) return false;
        i64 cur = 0;
        std::size_t cl = 0;
        best = a[0];
        bl = br = 0;
        for (std::size_t i = 0; i < a.size(); ++i) {
            if (i == 0 || cur <= 0) {
                cur = a[i];
                cl = i;
            } else
                cur += a[i];
            if (cur > best) {
                best = cur;
                bl = cl;
                br = i;
            }  // strict: earliest interval wins ties
        }
        return true;
    }

public:
    explicit WalletAnalyzer(Config c = Config())
        : cfg_(c), accIdx_(c.maxAccounts), seen_(1 << 16) {}

    // Validation order: amount -> self-transfer -> duplicate ID -> late -> accounts ->
    // funds -> limit. A rejected transaction changes nothing (no balance, no history, no
    // ID registered).
    Status submit(u64 id, i64 ts, Type type, u64 fromExt, u64 toExt, i64 amount) {
        if (amount <= 0 || amount > cfg_.maxAmountCents) return Status::INVALID_AMOUNT;
        if (type == Type::TRANSFER && fromExt == toExt) return Status::INVALID_TRANSFER;
        if (seen_.find(id) != NIL) return Status::DUPLICATE;
        if (ts < lastTs_) return Status::LATE;
        u32 f = NIL, t = NIL;
        if (type != Type::DEPOSIT) {
            f = accIdx_.find(fromExt);
            if (f == NIL) return Status::UNKNOWN_ACCOUNT;
            if (acc_[f].balance < amount)
                return Status::INSUFFICIENT_FUNDS;  // no overdraft
        }
        if (type != Type::WITHDRAW) {
            t = accIdx_.find(toExt);
            if (t == NIL && acc_.size() >= cfg_.maxAccounts) return Status::ACCOUNT_LIMIT;
        }
        // ---- commit: nothing below can fail ----
        if (type != Type::WITHDRAW && t == NIL) t = createAccount(toExt);
        u32 idx = (u32)txs_.size();
        txs_.push_back({id, ts, amount, f, t, type});
        seen_.put(id, 0);
        lastTs_ = ts;
        if (f != NIL) acc_[f].balance -= amount;
        if (t != NIL) acc_[t].balance += amount;  // a transfer is one atomic record
        ++gCount_;
        gSum_ += amount;
        expireGlobal(ts);
        if (gCount_ > peakCount_) {
            peakCount_ = gCount_;
            peakTs_ = ts;
        }
        if (f != NIL) link(f, idx, ts);
        if (t != NIL) link(t, idx, ts);
        if (f != NIL) checkFraud(f, id, ts);
        return Status::ACCEPTED;
    }
    Status deposit(u64 id, i64 ts, u64 acct, i64 c) {
        return submit(id, ts, Type::DEPOSIT, 0, acct, c);
    }
    Status withdraw(u64 id, i64 ts, u64 acct, i64 c) {
        return submit(id, ts, Type::WITHDRAW, acct, 0, c);
    }
    Status transfer(u64 id, i64 ts, u64 from, u64 to, i64 c) {
        return submit(id, ts, Type::TRANSFER, from, to, c);
    }

    bool balance(u64 ext, i64& out) const {
        u32 a = accIdx_.find(ext);
        if (a == NIL) return false;
        out = acc_[a].balance;
        return true;
    }
    // Windows are queried at max(now, last accepted timestamp); pointers only move
    // forward.
    Window globalWindow(i64 now) {
        expireGlobal(std::max(now, lastTs_));
        return {gCount_, gSum_};
    }
    bool accountWindow(u64 ext, i64 now, Window& w) {
        u32 a = accIdx_.find(ext);
        if (a == NIL) return false;
        expireAccount(a, std::max(now, lastTs_));
        w = {acc_[a].outCount, acc_[a].outSum};
        return true;
    }
    std::vector<HistRow> history(u64 ext, std::size_t maxRows) const {  // newest first
        std::vector<HistRow> rows;
        u32 a = accIdx_.find(ext);
        if (a == NIL) return rows;
        for (u32 n = acc_[a].tail; n != NIL && rows.size() < maxRows;
             n = nodes_[n].prev) {
            const Tx& t = txs_[nodes_[n].tx];
            bool out = (t.from == a);
            u32 p = out ? t.to : t.from;
            rows.push_back({t.id, t.ts, t.type, out ? -t.amount : t.amount, p != NIL,
                            p != NIL ? acc_[p].ext : 0});
        }
        return rows;
    }
    // Maximum net-flow interval (Kadane) over the account's chronological signed flows.
    Interval maxNetInflow(u64 ext) const {
        std::vector<i64> f;
        std::vector<u32> x;
        Interval v;
        if (!sequence(ext, f, x)) return v;
        i64 best;
        std::size_t l, r;
        if (!kadane(f, best, l, r)) return v;
        return makeInterval(x, l, r, best);
    }
    // Largest consecutive net outflow: Kadane on negated flows. ok=false if no net
    // outflow exists.
    Interval maxNetOutflow(u64 ext) const {
        std::vector<i64> f;
        std::vector<u32> x;
        Interval v;
        if (!sequence(ext, f, x)) return v;
        for (i64& e : f) e = -e;
        i64 best;
        std::size_t l, r;
        if (!kadane(f, best, l, r) || best <= 0) return v;
        return makeInterval(x, l, r, best);
    }
    // ---------- 4. Two pointers: contiguous runs of OUTFLOWS summing exactly to target
    // ----------
    TargetResult outflowIntervalsWithSum(u64 ext, i64 target) const {
        TargetResult res;
        std::vector<i64> f;
        std::vector<u32> x;
        if (target <= 0 || !sequence(ext, f, x)) return res;
        std::vector<i64> a;
        std::vector<u32> ax;  // keep outflows only (all values > 0)
        for (std::size_t i = 0; i < f.size(); ++i)
            if (f[i] < 0) {
                a.push_back(-f[i]);
                ax.push_back(x[i]);
            }
        std::size_t l = 0;
        i64 sum = 0, bestLen = 0;
        std::size_t bl = 0, br = 0;
        for (std::size_t r = 0; r < a.size(); ++r) {
            sum += a[r];
            while (sum > target)
                sum -= a[l++];  // l never exceeds r: a[r] > 0 and target > 0
            if (sum == target) {
                ++res.count;
                if ((i64)(r - l + 1) > bestLen) {
                    bestLen = (i64)(r - l + 1);
                    bl = l;
                    br = r;
                }
            }
        }
        if (res.count) res.longest = makeInterval(ax, bl, br, target);
        return res;
    }
    const std::vector<Alert>& alerts() const { return alerts_; }
    std::size_t accounts() const { return acc_.size(); }
    std::size_t ledgerSize() const { return txs_.size(); }
    std::size_t historyNodes() const { return nodes_.size(); }
    i64 peakGlobalCount() const { return peakCount_; }
    i64 peakGlobalTs() const { return peakTs_; }
    i64 sumBalances() const {
        i64 s = 0;
        for (const Account& a : acc_) s += a.balance;
        return s;
    }
    bool anyNegative() const {
        for (const Account& a : acc_)
            if (a.balance < 0) return true;
        return false;
    }
    const Tx& ledger(std::size_t i) const { return txs_[i]; }
    // naive O(history) recomputation used only by tests to cross-check the incremental
    // window
    Window naiveAccountWindow(u64 ext, i64 now) const {
        Window w;
        u32 a = accIdx_.find(ext);
        if (a == NIL) return w;
        for (u32 n = acc_[a].head; n != NIL; n = nodes_[n].next) {
            const Tx& t = txs_[nodes_[n].tx];
            if (t.from == a && t.ts > now - cfg_.windowSec && t.ts <= now) {
                ++w.count;
                w.sum += t.amount;
            }
        }
        return w;
    }
};
