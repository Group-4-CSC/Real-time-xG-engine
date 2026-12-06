from pymongo import MongoClient, ASCENDING
from pathlib import Path

import os
import pandas as pd
import sys
from dotenv import load_dotenv
from pymongo.errors import BulkWriteError

load_dotenv(dotenv_path='.env')

MONGO_USERNAME = os.getenv("MONGO_USERNAME")
MONGO_PASSWORD = os.getenv("MONGO_PASSWORD")
MONGO_HOST = os.getenv("MONGO_HOST")

uri = os.getenv("MONGO_URI").format(MONGO_USERNAME=MONGO_USERNAME, MONGO_PASSWORD=MONGO_PASSWORD, MONGO_HOST=MONGO_HOST)

client = MongoClient(uri)

shots_file_path = (
    Path(__file__).resolve().parent
    / "Clean_Statsbomb_Data"
    / "shotCollection.csv"
)

match_file_path = (
    Path(__file__).resolve().parent
    / "Clean_Statsbomb_Data"
    / "matchCollection.csv"
)

shots_df = pd.read_csv(shots_file_path)
matches_df = pd.read_csv(match_file_path)

shots_dict = shots_df.to_dict(orient="records")
matches_dict = matches_df.to_dict(orient="records")

# Test the mongdb connection
try:
    client.admin.command('ping')
    print("Pinged your deployment. You successfully connected to MongoDB!")

except Exception as e:
    print(f"Connection failed: {e}")

    #If connection fails exit with status message and status code 1.
    sys.exit("Exiting program due to MongoDB connection failure.")

# Create database and collections if they don't exist
DATABASE_NAME = "xg_database"
COLLECTION_NAMES = {"shotCollection": shots_dict, 
                    "matchCollection": matches_dict}
INDEXES = {"shotCollection": [("id", ASCENDING)],
            "matchCollection": [("MatchID", ASCENDING)]}

for collection_name, documents in COLLECTION_NAMES.items():
    try:                 
        # MongoDB will create the collection if it doesn't exist when you first insert a document
        # Create an index to enforce uniqueness on the specified field   
        client[DATABASE_NAME][collection_name].create_index(INDEXES[collection_name], unique=True)
        client[DATABASE_NAME][collection_name].insert_many(documents, ordered=False)
        print(f"Collection '{collection_name}' created in database '{DATABASE_NAME}'.")
       
    except BulkWriteError as e:
        non_duplicate_errors = [
            err for err in e.details.get("writeErrors", []) if err.get("code") != 11000
        ]

        # Re-raise if there were other errors (e.g., schema validation, timeouts)
        if non_duplicate_errors:
            raise

        # Otherwise, all errors were duplicates; log metrics and continue
        inserted_count = e.details.get("nInserted", 0)
        duplicate_count = len(e.details.get("writeErrors", []))
        print(f"Inserted {inserted_count} new records. Skipped {duplicate_count} duplicates.")

    except Exception as e:
        print(f"An Error occurred inserting record to MongoDB: {e}")