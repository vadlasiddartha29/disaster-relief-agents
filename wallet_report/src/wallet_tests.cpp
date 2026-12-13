#include <chrono>
#include <iostream>
#include "wallet_engine.hpp"
using namespace std;

static int passed = 0, failed = 0;
#define CHECK(cond) do { if (cond) ++passed; else { ++failed; \
    cout << "  FAIL line " << __LINE__ << ": " #cond "\n"; } } while (0)

static i64 bal(const WalletAnalyzer& w, u64 a) { i64 b = -1; w.balance(a, b); return b; }

static void t1_basic_transfer() {
    cout << "T1 basic ledger and transfer\n";
    WalletAnalyzer w;
    CHECK(w.deposit(1, 0, 1001, 10000) == Status::ACCEPTED);
    CHECK(w.deposit(2, 5, 1002, 5000) == Status::ACCEPTED);
    CHECK(w.withdraw(3, 10, 1001, 2500) == Status::ACCEPTED);
    CHECK(w.transfer(4, 15, 1001, 1002, 3000) == Status::ACCEPTED);
    CHECK(bal(w, 1001) == 4500 && bal(w, 1002) == 8000);
    CHECK(w.sumBalances() == 12500);               // 15000 deposited - 2500 withdrawn
    CHECK(w.ledgerSize() == 4 && w.historyNodes() == 5);   // transfer is ONE record, TWO nodes
    auto h1 = w.history(1001, 10), h2 = w.history(1002, 10);
    CHECK(h1.size() == 3 && h1[0].txId == 4 && h1[0].signedAmount == -3000 && h1[0].peer == 1002);
    CHECK(h2.size() == 2 && h2[0].txId == 4 && h2[0].signedAmount == 3000 && h2[0].peer == 1001);
    Window x; CHECK(w.accountWindow(1001, 15, x) && x.count == 2 && x.sum == 5500);
    CHECK(w.accountWindow(1002, 15, x) && x.count == 0 && x.sum == 0);   // receiver: no outflow
    CHECK(w.alerts().empty());
}
static void t2_duplicates_invalid() {
    cout << "T2 duplicate and invalid transactions\n";
    WalletAnalyzer w;
    w.deposit(1, 0, 1001, 10000); w.withdraw(3, 10, 1001, 2500); w.transfer(4, 15, 1001, 1002, 3000);
    CHECK(w.withdraw(3, 16, 1001, 2500) == Status::DUPLICATE);
    CHECK(w.withdraw(3, 16, 1001, 1) == Status::DUPLICATE);      // same ID, other content
    CHECK(bal(w, 1001) == 4500 && w.ledgerSize() == 3);
    CHECK(w.deposit(10, 16, 1001, 0) == Status::INVALID_AMOUNT);
    CHECK(w.deposit(11, 16, 1001, -5) == Status::INVALID_AMOUNT);
    CHECK(w.deposit(12, 16, 1001, 1000000000001LL) == Status::INVALID_AMOUNT);
    CHECK(w.transfer(13, 16, 1001, 1001, 10) == Status::INVALID_TRANSFER);
    CHECK(w.withdraw(14, 16, 9999, 10) == Status::UNKNOWN_ACCOUNT);
    CHECK(w.transfer(15, 16, 9999, 1001, 10) == Status::UNKNOWN_ACCOUNT);
    CHECK(w.deposit(16, 14, 1001, 10) == Status::LATE);          // 14 < last accepted 15
    CHECK(w.deposit(16, 15, 1001, 10) == Status::ACCEPTED);      // equal timestamp allowed
    CHECK(w.accounts() == 2);                                     // no account created by rejects
}
static void t3_overdraft() {
    cout << "T3 overdraft policy\n";
    WalletAnalyzer w;
    w.deposit(1, 0, 1001, 4500);
    CHECK(w.withdraw(2, 1, 1001, 4501) == Status::INSUFFICIENT_FUNDS);
    CHECK(w.transfer(3, 1, 1001, 3003, 4501) == Status::INSUFFICIENT_FUNDS);
    CHECK(w.accounts() == 1);                                     // receiver 3003 not created
    CHECK(bal(w, 1001) == 4500 && w.ledgerSize() == 1);
    CHECK(w.withdraw(4, 2, 1001, 4500) == Status::ACCEPTED);      // exactly the balance
    CHECK(bal(w, 1001) == 0);
    CHECK(w.withdraw(5, 3, 1001, 1) == Status::INSUFFICIENT_FUNDS);
    CHECK(w.withdraw(2, 4, 1001, 1) == Status::INSUFFICIENT_FUNDS); // rejected ID 2 was never registered...
    CHECK(w.deposit(2, 5, 1001, 100) == Status::ACCEPTED);          // ...so it can be reused
    CHECK(!w.anyNegative());
}
static void t4_fraud_window() {
    cout << "T4 fraud window (count rule, sum rule, expiry, rising edge)\n";
    WalletAnalyzer w;
    w.deposit(1, 0, 2001, 1000000);
    w.withdraw(2, 10, 2001, 100000); w.withdraw(3, 20, 2001, 100000);
    CHECK(w.alerts().empty());
    w.withdraw(4, 30, 2001, 100000);
    CHECK(w.alerts().size() == 1 && w.alerts()[0].txId == 4 && w.alerts()[0].count == 3 && w.alerts()[0].sum == 300000);
    w.withdraw(5, 40, 2001, 100000);                              // still hot: no repeat alert
    CHECK(w.alerts().size() == 1);
    Window x; CHECK(w.accountWindow(2001, 95, x) && x.count == 1 && x.sum == 100000);  // only t=40
    w.withdraw(6, 200, 2001, 100000);                             // window restarted, cooled down
    CHECK(w.alerts().size() == 1);
    w.withdraw(7, 210, 2001, 450000);                             // 1000.00 + 4500.00 = 5500.00 >= 5000.00
    CHECK(w.alerts().size() == 2 && w.alerts()[1].txId == 7 && w.alerts()[1].count == 2 && w.alerts()[1].sum == 550000);
    CHECK(bal(w, 2001) == 50000);
}
static void t5_window_boundary() {
    cout << "T5 window boundary (ts <= now - W expires)\n";
    WalletAnalyzer w;
    w.deposit(1, 0, 2001, 5000); w.withdraw(2, 10, 2001, 1000);
    Window g = w.globalWindow(59); CHECK(g.count == 2 && g.sum == 6000);
    g = w.globalWindow(60);        CHECK(g.count == 1 && g.sum == 1000);   // t=0 expires at 60
    Window a; CHECK(w.accountWindow(2001, 69, a) && a.count == 1);
    CHECK(w.accountWindow(2001, 70, a) && a.count == 0 && a.sum == 0);     // t=10 expires at 70
    g = w.globalWindow(70);        CHECK(g.count == 0 && g.sum == 0);
}
static void t6_two_pointers() {
    cout << "T6 two pointers: outflow runs with exact target sum\n";
    WalletAnalyzer w;
    w.deposit(1, 0, 4001, 100000);
    i64 amts[] = {200, 300, 100, 100, 500, 200, 300};
    for (int i = 0; i < 7; ++i) { w.withdraw(10 + i, 1 + i, 4001, amts[i]); if (i == 3) w.deposit(50, 4, 4001, 777); }
    TargetResult r = w.outflowIntervalsWithSum(4001, 600);        // inflows must be ignored
    CHECK(r.count == 2 && r.longest.l == 0 && r.longest.r == 2 && r.longest.firstTx == 10 && r.longest.lastTx == 12);
    CHECK(w.outflowIntervalsWithSum(4001, 1700).count == 1);      // whole outflow sequence
    CHECK(w.outflowIntervalsWithSum(4001, 50).count == 0);        // nothing matches
    CHECK(w.outflowIntervalsWithSum(4001, 0).count == 0);         // invalid target
    CHECK(w.outflowIntervalsWithSum(77777, 100).count == 0);      // unknown account
    CHECK(w.outflowIntervalsWithSum(4001, 200).count == 3);       // [200], [100,100], [200]
}
static void t7_kadane() {
    cout << "T7 Kadane: maximum net inflow and net outflow\n";
    WalletAnalyzer w;
    w.deposit(1, 1, 3001, 1000); w.withdraw(2, 2, 3001, 200); w.deposit(3, 3, 3001, 300);
    w.withdraw(4, 4, 3001, 900); w.deposit(5, 5, 3001, 400);  w.deposit(6, 6, 3001, 100);
    w.withdraw(7, 7, 3001, 50);
    Interval in = w.maxNetInflow(3001), out = w.maxNetOutflow(3001);
    CHECK(in.ok && in.sum == 1100 && in.l == 0 && in.r == 2);
    CHECK(out.ok && out.sum == 900 && out.l == 3 && out.r == 3 && out.firstTx == 4);
    WalletAnalyzer d; d.deposit(1, 1, 5001, 100); d.deposit(2, 2, 5001, 50); d.deposit(3, 3, 5001, 70);
    CHECK(!d.maxNetOutflow(5001).ok);                              // deposits only: no outflow interval
    Interval one = d.maxNetInflow(5001); CHECK(one.ok && one.sum == 220 && one.l == 0 && one.r == 2);
    WalletAnalyzer s; s.deposit(1, 1, 6001, 500);                  // single-element sequence
    Interval si = s.maxNetInflow(6001); CHECK(si.ok && si.sum == 500 && si.l == 0 && si.r == 0);
    CHECK(!s.maxNetInflow(424242).ok);                             // unknown account
}
static void t8_account_limit() {
    cout << "T8 account limit\n";
    Config c; c.maxAccounts = 2; WalletAnalyzer w(c);
    CHECK(w.deposit(1, 0, 1, 100) == Status::ACCEPTED);
    CHECK(w.deposit(2, 0, 2, 100) == Status::ACCEPTED);
    CHECK(w.deposit(3, 0, 3, 100) == Status::ACCOUNT_LIMIT);
    CHECK(w.transfer(4, 0, 1, 2, 50) == Status::ACCEPTED);         // existing accounts still work
    CHECK(w.transfer(5, 0, 1, 9, 50) == Status::ACCOUNT_LIMIT);
    CHECK(w.accounts() == 2 && bal(w, 1) == 50);
}
static void t9_large() {
    cout << "T9 large input: 1,000,000 submissions, 100,000 accounts (deterministic)\n";
    const u32 A = 100000; const int N = 1000000;
    WalletAnalyzer w;
    u64 rng = 12345;
    auto next = [&]() { rng = rng * 6364136223846793005ULL + 1442695040888963407ULL; return rng >> 33; };
    auto acct = [&](u64 k) { return 5000000ULL + k * 7ULL; };       // sparse external IDs
    long long counts[8] = {0}; i64 deposited = 0, withdrawn = 0; i64 ts = 0; u64 id = 0, lastId = 0;
    auto t0 = chrono::steady_clock::now();
    for (int i = 0; i < N; ++i) {
        Status s;
        if (i >= (int)A && i % 1000 == 999) {                                      // injected replay of previous ID
            s = w.deposit(lastId, ts, acct(next() % A), 100);
            if (s == Status::ACCEPTED) deposited += 100;            // replay of a REJECTED id is legal
        } else {
            if (i >= (int)A) ts += (i64)(next() % 3);
            ++id; lastId = id;
            int kind = (i < (int)A) ? 0 : (int)(next() % 10);       // first 100,000: one deposit per account
            i64 amt = 1 + (i64)(next() % 50000);
            u64 a = (i < (int)A) ? acct((u64)i) : acct(next() % A);
            if (kind < 4)      { s = w.deposit(id, ts, a, amt); if (s == Status::ACCEPTED) deposited += amt; }
            else if (kind < 7) { s = w.withdraw(id, ts, a, amt); if (s == Status::ACCEPTED) withdrawn += amt; }
            else               { s = w.transfer(id, ts, a, acct(next() % A), amt); }
        }
        ++counts[(int)s];
    }
    double sec = chrono::duration<double>(chrono::steady_clock::now() - t0).count();
    for (int s = 0; s < 8; ++s) cout << "  " << statusName((Status)s) << " = " << counts[s] << "\n";
    cout << "  accounts = " << w.accounts() << ", ledger = " << w.ledgerSize()
         << ", history nodes = " << w.historyNodes() << ", alerts = " << w.alerts().size() << "\n";
    cout << "  peak global window count = " << w.peakGlobalCount() << " at t=" << w.peakGlobalTs() << "\n";
    CHECK(w.accounts() <= A);
    CHECK(!w.anyNegative());
    CHECK(w.sumBalances() == deposited - withdrawn);               // transfers conserve money
    long long transfers = 0, plain = 0;
    for (std::size_t i = 0; i < w.ledgerSize(); ++i) (w.ledger(i).type == Type::TRANSFER ? transfers : plain)++;
    CHECK((long long)w.historyNodes() == plain + 2 * transfers);   // 1 node per deposit/withdraw, 2 per transfer
    CHECK((long long)w.ledgerSize() == counts[0]);
    i64 now = ts; int sampleOk = 0, sampleN = 0;                   // incremental vs naive windows
    for (u64 k = 0; k < A; k += 997) {
        Window inc; w.accountWindow(acct(k), now, inc); Window nv = w.naiveAccountWindow(acct(k), now);
        ++sampleN; if (inc.count == nv.count && inc.sum == nv.sum) ++sampleOk;
    }
    CHECK(sampleOk == sampleN);
    Window g = w.globalWindow(now); i64 nc = 0, ns = 0;
    for (std::size_t i = 0; i < w.ledgerSize(); ++i) if (w.ledger(i).ts > now - 60) { ++nc; ns += w.ledger(i).amount; }
    CHECK(g.count == nc && g.sum == ns);
    cout << "  sampled accounts checked against naive window: " << sampleOk << "/" << sampleN << "\n";
    cerr << "  [local timing, not reported] " << sec << " s\n";
}
int main() {
    t1_basic_transfer(); t2_duplicates_invalid(); t3_overdraft(); t4_fraud_window();
    t5_window_boundary(); t6_two_pointers(); t7_kadane(); t8_account_limit(); t9_large();
    cout << "checks passed: " << passed << ", failed: " << failed << "\n";
    return failed ? 1 : 0;
}
