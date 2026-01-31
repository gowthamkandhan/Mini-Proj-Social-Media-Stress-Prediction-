# train_model.py
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.svm import LinearSVC
from sklearn.pipeline import Pipeline
from sklearn.metrics import accuracy_score
import pickle

# ---- load your dataset (edit if needed) ----
df = pd.read_csv("dreaddit-train.csv")  # needs columns: text, label
df = df.dropna(subset=["text", "label"])

X = df["text"].astype(str)
y = df["label"].astype(int)

# ---- simple TF-IDF + Linear SVM pipeline ----
vectorizer = TfidfVectorizer(max_features=5000, stop_words="english")
X_vec = vectorizer.fit_transform(X)

model = LinearSVC()  # fast & good for text
model.fit(X_vec, y)

# quick validation
X_train, X_test, y_train, y_test = train_test_split(X_vec, y, test_size=0.2, random_state=42)
pred = model.predict(X_test)
print("Validation accuracy:", accuracy_score(y_test, pred))

# ---- save artifacts ----
with open("model.pkl", "wb") as f:
    pickle.dump(model, f)

with open("vectorizer.pkl", "wb") as f:
    pickle.dump(vectorizer, f)

print("Saved model.pkl and vectorizer.pkl")
