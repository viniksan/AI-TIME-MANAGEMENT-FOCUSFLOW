import pandas as pd
import json
import os

from sklearn.model_selection import train_test_split
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
import joblib

# Project paths
DATA_PATH = "ml/data/AI_Time_Management_Dataset.csv"
MODEL_DIR = "ml/models"

os.makedirs(MODEL_DIR, exist_ok=True)

print("\n====================================")
print(" AI TIME MANAGEMENT - MODEL TRAINING")
print("====================================")

# 1. Load dataset
df = pd.read_csv(DATA_PATH)

print("\nDataset loaded successfully!")
print("Rows:", df.shape[0])
print("Columns:", df.shape[1])

# 2. Select prediction target
TARGET = "productivity_level"

# Use only information available before task execution.
features = [
    "user_role",
    "department",
    "work_start_hour",
    "work_end_hour",
    "preferred_focus_period",
    "daily_work_capacity_hours",
    "task_type",
    "task_priority",
    "task_complexity_1_to_5",
    "planned_duration_minutes"
]

# 3. Prepare data
X = df[features].copy()
y = df[TARGET].copy()

valid = y.notna()
X = X.loc[valid]
y = y.loc[valid]

categorical_features = X.select_dtypes(
    include=["object"]
).columns.tolist()

numerical_features = X.select_dtypes(
    include=["number"]
).columns.tolist()

# 4. Preprocessing
numeric_pipeline = Pipeline([
    ("imputer", SimpleImputer(strategy="median")),
    ("scaler", StandardScaler())
])

categorical_pipeline = Pipeline([
    ("imputer", SimpleImputer(strategy="most_frequent")),
    ("encoder", OneHotEncoder(handle_unknown="ignore"))
])

preprocessor = ColumnTransformer([
    ("numeric", numeric_pipeline, numerical_features),
    ("categorical", categorical_pipeline, categorical_features)
])

# 5. Machine learning model
model = Pipeline([
    ("preprocessor", preprocessor),
    ("classifier", RandomForestClassifier(
        n_estimators=200,
        max_depth=10,
        random_state=42,
        class_weight="balanced"
    ))
])

# 6. Split dataset
X_train, X_test, y_train, y_test = train_test_split(
    X,
    y,
    test_size=0.20,
    random_state=42,
    stratify=y
)

print("\nTraining records:", len(X_train))
print("Testing records:", len(X_test))

# 7. Train model
print("\nTraining model...")

model.fit(X_train, y_train)

# 8. Evaluate model
predictions = model.predict(X_test)

accuracy = accuracy_score(y_test, predictions)

print("\n====================================")
print(" MODEL EVALUATION")
print("====================================")

print(f"\nAccuracy: {accuracy * 100:.2f}%")

print("\nClassification Report:")
print(classification_report(y_test, predictions, zero_division=0))

print("\nConfusion Matrix:")
print(confusion_matrix(y_test, predictions).tolist())

# 9. Save trained model
model_path = os.path.join(
    MODEL_DIR,
    "productivity_model.joblib"
)

joblib.dump(model, model_path)

# 10. Save evaluation results
results = {
    "model": "Random Forest Classifier",
    "target": TARGET,
    "accuracy": round(float(accuracy), 4),
    "training_records": len(X_train),
    "testing_records": len(X_test),
    "features": features
}

with open(
    os.path.join(MODEL_DIR, "training_results.json"),
    "w"
) as file:
    json.dump(results, file, indent=4)

print("\n====================================")
print(" TRAINING COMPLETED SUCCESSFULLY!")
print("====================================")
print("\nSaved model:", model_path)
print("\nSaved results: ml/models/training_results.json")
