# Digital Wallet Transaction History and Fraud Window (AIML-2E, Learning Group 03)

Files
- `Digital_Wallet_Fraud_Window_Report.docx` – the report (design, algorithms, code, complexity, tests, benchmark plan).
- `src/wallet_engine.hpp` – C++17 engine: hash index, linked-list histories, sliding windows, two pointers, Kadane.
- `src/wallet_demo.cpp` – small demonstration (sample output in report Section 8.1).
- `src/wallet_tests.cpp` – 71 self-checks, including the deterministic 1,000,000-transaction / 100,000-account test.

Build and run
    g++ -std=c++17 -O2 -Wall -Wextra src/wallet_demo.cpp  -o wallet_demo  && ./wallet_demo
    g++ -std=c++17 -O2 -Wall -Wextra src/wallet_tests.cpp -o wallet_tests && ./wallet_tests

Notes: money is integer cents; timestamps are non-decreasing seconds; no benchmark timings are claimed
(the test program prints its large-test elapsed time to stderr only).
