# DDoS Detection and Prevention with Kafka, Spark and Machine Learning

Classifies network flows as Normal or Attack in near real time,
raises alerts and simulates blocking of source IPs.

**Pipeline:** Producer → Kafka → Spark Structured Streaming →
XGBoost → SQLite → Streamlit dashboard

## Results (CIC-IDS2017 Friday DDoS file)
- Compared Logistic Regression, Decision Tree, Random Forest, XGBoost
- XGBoost: no errors on the held-out test split (see results/comparison.csv)
- 20,000 flows streamed; median latency 2.68 s, p95 3.46 s
- Processing capacity: about 1,233 flows/sec on one laptop

## Run
1. `pip install -r requirements.txt`
2. Put the dataset at `data/raw/ddos.csv`
3. `python src/preprocess.py`, then `python src/train_model.py`
4. `docker compose up -d` and create the topic `network-flows`
5. `python src/spark_streaming.py`
6. `python src/producer.py`
7. `streamlit run dashboard/app.py`

Windows also needs Java 17 and winutils in `C:\hadoop\bin`.

## Limitations
- One dataset and one attack capture; real traffic may score lower
- Source IPs are synthetic, assigned using labels
- Blocking is simulated, not done on a firewall