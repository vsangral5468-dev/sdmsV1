from elasticsearch import Elasticsearch

# 👇 PASTE YOUR ACTUAL PASSWORD HERE (keep the quotes)
ES_PASSWORD = "oFk-ioGkli2DEq1MJL=t"

print("🔌 Connecting to Elasticsearch (HTTPS with password)...")

try:
    es = Elasticsearch(
        "https://localhost:9200",
        basic_auth=("elastic", ES_PASSWORD),   # <-- Correct: just the variable name, NO '=' sign
        verify_certs=False,
        request_timeout=60
    )

    if not es.ping():
        print("❌ Failed to connect! Check your password and ensure ES is running.")
        exit()

    print("✅ Connected successfully!")

    index_name = "smartdms_documents"

    if es.indices.exists(index=index_name):
        print(f"🗑️ Deleting old index '{index_name}'...")
        es.indices.delete(index=index_name)

    print(f"🚀 Creating index '{index_name}'...")

    es.indices.create(index=index_name, settings={
        "number_of_shards": 1,
        "number_of_replicas": 0
    }, mappings={
        "properties": {
            "asset_id": { "type": "keyword" },
            "original_filename": { "type": "text", "fields": { "keyword": { "type": "keyword" } } },
            "mime_type": { "type": "keyword" },
            "context_type": { "type": "keyword" },
            "context_id": { "type": "keyword" },
            "extracted_text": { "type": "text" },
            "file_size_bytes": { "type": "long" },
            "uploaded_by": { "type": "keyword" },
            "uploaded_at": { "type": "date" }
        }
    })

    print("🎉 SUCCESS! Index created. Your pipeline is ready for uploads.")

except Exception as e:
    print(f"❌ Connection failed with error: {e}")