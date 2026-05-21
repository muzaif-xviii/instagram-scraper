import pandas as pd
from pathlib import Path

Path("data").mkdir(exist_ok=True)
sample = pd.DataFrame({
    "username": [
        "cristiano",
        "kyliejenner",
        "leomessi",
        "selenagomez",
        "therock",
    ]
})
sample.to_excel("data/input.xlsx", index=False)
print("Created data/input.xlsx with sample usernames.")
