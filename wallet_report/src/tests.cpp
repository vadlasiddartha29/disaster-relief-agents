// tests.cpp - self-checking tests T1 to T9 (T9 is the 1,000,000 transaction test)
// Compile: g++ -std=c++17 -O2 -Wall -Wextra tests.cpp -o wallet_tests

#include "wallet.h"

int passed = 0, failed = 0;

#define CHECK(cond) \
    do { if (cond) passed++; else { failed++; \
         cout << "  FAIL line " << __LINE__ << ": " #cond "\n"; } } while (0)

ll balanceOf(WalletAnalyzer& w, ll id) {
    ll b = -1;
    w.balance(id, b);
    return b;
}

void test1() {
    cout << "T1 basic ledger and transfer\n";
    WalletAnalyzer w;
    CHECK(w.deposit(1, 0, 1001, 10000) == ACCEPTED);
    CHECK(w.deposit(2, 5, 1002, 5000) == ACCEPTED);
    CHECK(w.withdraw(3, 10, 1001, 2500) == ACCEPTED);
    CHECK(w.transfer(4, 15, 1001, 1002, 3000) == ACCEPTED);
    CHECK(balanceOf(w, 1001) == 4500 && balanceOf(w, 1002) == 8000);
    CHECK(w.sumBalances() == 12500);                 // 15000 deposited - 2500 withdrawn
    CHECK(w.ledgerSize() == 4 && w.historyNodes() == 5);   // transfer: 1 record, 2 nodes
    vector<HistoryRow> h1 = w.history(1001, 10);
    vector<HistoryRow> h2 = w.history(1002, 10);
    CHECK(h1.size() == 3 && h1[0].txId == 4 && h1[0].signedAmount == -3000);
    CHECK(h1[0].peerId == 1002);
    CHECK(h2.size() == 2 && h2[0].txId == 4 && h2[0].signedAmount == 3000);
    CHECK(h2[0].peerId == 1001);
    Window x;
    CHECK(w.accountWindow(1001, 15, x) && x.count == 2 && x.sum == 5500);
    CHECK(w.accountWindow(1002, 15, x) && x.count == 0 && x.sum == 0);
    CHECK(w.alerts().empty());
}

void test2() {
    cout << "T2 duplicate and invalid transactions\n";
    WalletAnalyzer w;
    w.deposit(1, 0, 1001, 10000);
    w.withdraw(3, 10, 1001, 2500);
    w.transfer(4, 15, 1001, 1002, 3000);
    CHECK(w.withdraw(3, 16, 1001, 2500) == DUPLICATE);
    CHECK(w.withdraw(3, 16, 1001, 1) == DUPLICATE);        // same id, other amount
    CHECK(balanceOf(w, 1001) == 4500 && w.ledgerSize() == 3);
    CHECK(w.deposit(10, 16, 1001, 0) == INVALID_AMOUNT);
    CHECK(w.deposit(11, 16, 1001, -5) == INVALID_AMOUNT);
    CHECK(w.deposit(12, 16, 1001, 1000000000001LL) == INVALID_AMOUNT);
    CHECK(w.transfer(13, 16, 1001, 1001, 10) == INVALID_TRANSFER);
    CHECK(w.withdraw(14, 16, 9999, 10) == UNKNOWN_ACCOUNT);
    CHECK(w.transfer(15, 16, 9999, 1001, 10) == UNKNOWN_ACCOUNT);
    CHECK(w.deposit(16, 14, 1001, 10) == LATE);            // 14 is before 15
    CHECK(w.deposit(16, 15, 1001, 10) == ACCEPTED);        // equal time is allowed
    CHECK(w.accountCount() == 2);                          // rejects create no account
}

void test3() {
    cout << "T3 overdraft policy\n";
    WalletAnalyzer w;
    w.deposit(1, 0, 1001, 4500);
    CHECK(w.withdraw(2, 1, 1001, 4501) == INSUFFICIENT_FUNDS);
    CHECK(w.transfer(3, 1, 1001, 3003, 4501) == INSUFFICIENT_FUNDS);
    CHECK(w.accountCount() == 1);                          // account 3003 not created
    CHECK(balanceOf(w, 1001) == 4500 && w.ledgerSize() == 1);
    CHECK(w.withdraw(4, 2, 1001, 4500) == ACCEPTED);       // exactly the balance
    CHECK(balanceOf(w, 1001) == 0);
    CHECK(w.withdraw(5, 3, 1001, 1) == INSUFFICIENT_FUNDS);
    CHECK(w.withdraw(2, 4, 1001, 1) == INSUFFICIENT_FUNDS);   // id 2 was never accepted
    CHECK(w.deposit(2, 5, 1001, 100) == ACCEPTED);            // so it can be reused
    CHECK(!w.anyNegative());
}

void test4() {
    cout << "T4 fraud window (count rule, sum rule, expiry, rising edge)\n";
    WalletAnalyzer w;
    w.deposit(1, 0, 2001, 1000000);
    w.withdraw(2, 10, 2001, 100000);
    w.withdraw(3, 20, 2001, 100000);
    CHECK(w.alerts().empty());
    w.withdraw(4, 30, 2001, 100000);
    CHECK(w.alerts().size() == 1);
    CHECK(w.alerts()[0].txId == 4 && w.alerts()[0].count == 3);
    CHECK(w.alerts()[0].sum == 300000);
    w.withdraw(5, 40, 2001, 100000);                  // still hot: no second alert
    CHECK(w.alerts().size() == 1);
    Window x;
    CHECK(w.accountWindow(2001, 95, x) && x.count == 1 && x.sum == 100000);
    w.withdraw(6, 200, 2001, 100000);                 // window restarted
    CHECK(w.alerts().size() == 1);
    w.withdraw(7, 210, 2001, 450000);                 // 1000.00 + 4500.00 >= 5000.00
    CHECK(w.alerts().size() == 2);
    CHECK(w.alerts()[1].txId == 7 && w.alerts()[1].count == 2);
    CHECK(w.alerts()[1].sum == 550000);
    CHECK(balanceOf(w, 2001) == 50000);
}

void test5() {
    cout << "T5 window boundary (ts <= now - W means expired)\n";
    WalletAnalyzer w;
    w.deposit(1, 0, 2001, 5000);
    w.withdraw(2, 10, 2001, 1000);
    Window g = w.globalWindow(59);
    CHECK(g.count == 2 && g.sum == 6000);
    g = w.globalWindow(60);
    CHECK(g.count == 1 && g.sum == 1000);              // t=0 expires at 60
    Window a;
    CHECK(w.accountWindow(2001, 69, a) && a.count == 1);
    CHECK(w.accountWindow(2001, 70, a) && a.count == 0 && a.sum == 0);
    g = w.globalWindow(70);
    CHECK(g.count == 0 && g.sum == 0);
}

void test6() {
    cout << "T6 two pointers: outflow runs with an exact target sum\n";
    WalletAnalyzer w;
    w.deposit(1, 0, 4001, 100000);
    ll amounts[7] = {200, 300, 100, 100, 500, 200, 300};
    for (int i = 0; i < 7; i++) {
        w.withdraw(10 + i, 1 + i, 4001, amounts[i]);
        if (i == 3) w.deposit(50, 4, 4001, 777);       // an inflow in the middle
    }
    TargetResult r = w.outflowRunsWithSum(4001, 600);
    CHECK(r.count == 2);
    CHECK(r.longest.startPos == 0 && r.longest.endPos == 2);
    CHECK(r.longest.firstTxId == 10 && r.longest.lastTxId == 12);
    CHECK(w.outflowRunsWithSum(4001, 1700).count == 1);   // all seven outflows
    CHECK(w.outflowRunsWithSum(4001, 50).count == 0);
    CHECK(w.outflowRunsWithSum(4001, 0).count == 0);      // invalid target
    CHECK(w.outflowRunsWithSum(77777, 100).count == 0);   // unknown account
    CHECK(w.outflowRunsWithSum(4001, 200).count == 3);    // [200] [100,100] [200]
}

void test7() {
    cout << "T7 Kadane: maximum net inflow and net outflow\n";
    WalletAnalyzer w;
    w.deposit(1, 1, 3001, 1000);
    w.withdraw(2, 2, 3001, 200);
    w.deposit(3, 3, 3001, 300);
    w.withdraw(4, 4, 3001, 900);
    w.deposit(5, 5, 3001, 400);
    w.deposit(6, 6, 3001, 100);
    w.withdraw(7, 7, 3001, 50);
    Interval in = w.maxNetInflow(3001);
    Interval out = w.maxNetOutflow(3001);
    CHECK(in.found && in.sum == 1100 && in.startPos == 0 && in.endPos == 2);
    CHECK(out.found && out.sum == 900 && out.startPos == 3 && out.endPos == 3);
    CHECK(out.firstTxId == 4);

    WalletAnalyzer d;                                   // deposits only
    d.deposit(1, 1, 5001, 100);
    d.deposit(2, 2, 5001, 50);
    d.deposit(3, 3, 5001, 70);
    CHECK(!d.maxNetOutflow(5001).found);                // negated list is all negative
    Interval one = d.maxNetInflow(5001);
    CHECK(one.found && one.sum == 220 && one.startPos == 0 && one.endPos == 2);

    WalletAnalyzer s;                                   // a single transaction
    s.deposit(1, 1, 6001, 500);
    Interval si = s.maxNetInflow(6001);
    CHECK(si.found && si.sum == 500 && si.startPos == 0 && si.endPos == 0);
    CHECK(!s.maxNetInflow(424242).found);               // unknown account
}

void test8() {
    cout << "T8 account limit\n";
    WalletAnalyzer w(60, 3, 500000, 2);                 // at most 2 accounts
    CHECK(w.deposit(1, 0, 1, 100) == ACCEPTED);
    CHECK(w.deposit(2, 0, 2, 100) == ACCEPTED);
    CHECK(w.deposit(3, 0, 3, 100) == ACCOUNT_LIMIT);
    CHECK(w.transfer(4, 0, 1, 2, 50) == ACCEPTED);      // existing accounts still work
    CHECK(w.transfer(5, 0, 1, 9, 50) == ACCOUNT_LIMIT);
    CHECK(w.accountCount() == 2 && balanceOf(w, 1) == 50);
}

void test9() {
    cout << "T9 large input: 1,000,000 submissions, 100,000 accounts\n";
    const int A = 100000;
    const int N = 1000000;
    WalletAnalyzer w;
    unsigned long long seed = 12345;                    // simple random generator
    ll counts[8] = {0, 0, 0, 0, 0, 0, 0, 0};
    ll deposited = 0, withdrawn = 0;
    ll ts = 0, id = 0, lastId = 0;

    for (int i = 0; i < N; i++) {
        Status s;
        if (i >= A && i % 1000 == 999) {
            // replay the previous id (a duplicate unless that id was rejected)
            seed = seed * 6364136223846793005ULL + 1442695040888963407ULL;
            ll acc = 5000000 + (ll)((seed >> 33) % A) * 7;
            s = w.deposit(lastId, ts, acc, 100);
            if (s == ACCEPTED) deposited += 100;
        } else {
            if (i >= A) {
                seed = seed * 6364136223846793005ULL + 1442695040888963407ULL;
                ts += (ll)((seed >> 33) % 3);           // time moves 0, 1 or 2 seconds
            }
            id++;
            lastId = id;
            int kind = 0;
            ll acc;
            seed = seed * 6364136223846793005ULL + 1442695040888963407ULL;
            ll amount = 1 + (ll)((seed >> 33) % 50000);
            if (i < A) {
                acc = 5000000 + (ll)i * 7;               // first 100,000: one deposit each
            } else {
                seed = seed * 6364136223846793005ULL + 1442695040888963407ULL;
                kind = (int)((seed >> 33) % 10);
                seed = seed * 6364136223846793005ULL + 1442695040888963407ULL;
                acc = 5000000 + (ll)((seed >> 33) % A) * 7;
            }
            if (kind < 4) {
                s = w.deposit(id, ts, acc, amount);
                if (s == ACCEPTED) deposited += amount;
            } else if (kind < 7) {
                s = w.withdraw(id, ts, acc, amount);
                if (s == ACCEPTED) withdrawn += amount;
            } else {
                seed = seed * 6364136223846793005ULL + 1442695040888963407ULL;
                ll other = 5000000 + (ll)((seed >> 33) % A) * 7;
                s = w.transfer(id, ts, acc, other, amount);
            }
        }
        counts[s]++;
    }

    for (int s = 0; s < 8; s++)
        cout << "  " << statusName((Status)s) << " = " << counts[s] << "\n";
    cout << "  accounts = " << w.accountCount() << ", ledger = " << w.ledgerSize()
         << ", history nodes = " << w.historyNodes()
         << ", alerts = " << w.alerts().size() << "\n";
    cout << "  peak global window count = " << w.peakGlobalCount()
         << " at t=" << w.peakGlobalTs() << "\n";

    CHECK(w.accountCount() == A);
    CHECK(!w.anyNegative());
    CHECK(w.sumBalances() == deposited - withdrawn);     // transfers keep money constant
    ll transfers = 0, others = 0;
    for (int i = 0; i < w.ledgerSize(); i++) {
        if (w.ledgerAt(i).type == TRANSFER) transfers++;
        else others++;
    }
    CHECK(w.historyNodes() == others + 2 * transfers);
    CHECK(w.ledgerSize() == counts[ACCEPTED]);

    // compare the fast window with the slow one for some accounts
    int checkedOk = 0, checkedTotal = 0;
    for (int k = 0; k < A; k += 997) {
        ll acc = 5000000 + (ll)k * 7;
        Window fast;
        w.accountWindow(acc, ts, fast);
        Window slow = w.slowAccountWindow(acc, ts);
        checkedTotal++;
        if (fast.count == slow.count && fast.sum == slow.sum) checkedOk++;
    }
    CHECK(checkedOk == checkedTotal);
    Window g = w.globalWindow(ts);
    ll slowCount = 0, slowSum = 0;
    for (int i = 0; i < w.ledgerSize(); i++) {
        if (w.ledgerAt(i).ts > ts - 60) {
            slowCount++;
            slowSum += w.ledgerAt(i).amount;
        }
    }
    CHECK(g.count == slowCount && g.sum == slowSum);
    cout << "  accounts compared with slow window: " << checkedOk << "/" << checkedTotal
         << "\n";
}

int main() {
    test1(); test2(); test3(); test4(); test5();
    test6(); test7(); test8(); test9();
    cout << "checks passed: " << passed << ", failed: " << failed << "\n";
    return failed == 0 ? 0 : 1;
}
