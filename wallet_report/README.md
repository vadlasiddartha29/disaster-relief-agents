# Digital Wallet Transaction History and Fraud Window (AIML-2E, Learning Group 03)

Files
- `Digital_Wallet_Fraud_Window_Report.docx` - the report (design, algorithms, code, complexity, tests, benchmark plan).
- `src/wallet.h`   - data structures + WalletAnalyzer: hash tables, linked lists, sliding windows, two pointers, Kadane.
- `src/main.cpp`   - small demonstration (its output is in report Section 8.1).
- `src/tests.cpp`  - self-checking tests T1-T9, including the deterministic 1,000,000-transaction / 100,000-account test.

Build and run (from the `src` folder)
    g++ -std=c++17 -O2 -Wall -Wextra main.cpp  -o wallet_demo  && ./wallet_demo
    g++ -std=c++17 -O2 -Wall -Wextra tests.cpp -o wallet_tests && ./wallet_tests

Notes: money is integer cents; timestamps are non-decreasing seconds; no benchmark timings are claimed.
