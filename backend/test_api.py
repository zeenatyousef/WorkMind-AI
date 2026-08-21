import asyncio
from httpx import AsyncClient, ASGITransport
import sys
import os
import random
import string
from datetime import datetime, timedelta, timezone

# Add project root to python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.main import app
from app.core.database import engine
from sqlalchemy import text

def get_random_string(length=8):
    letters = string.ascii_lowercase
    return ''.join(random.choice(letters) for i in range(length))

async def register_cosine_similarity():
    async with engine.begin() as conn:
        await conn.execute(text("""
            CREATE OR REPLACE FUNCTION cosine_similarity(a double precision[], b double precision[])
            RETURNS double precision AS $$
            DECLARE
                s double precision := 0;
                na double precision := 0;
                nb double precision := 0;
                i integer;
            BEGIN
                IF array_length(a, 1) != array_length(b, 1) THEN
                    RETURN 0;
                END IF;
                FOR i IN 1..array_length(a, 1) LOOP
                    s := s + a[i] * b[i];
                    na := na + a[i] * a[i];
                    nb := nb + b[i] * b[i];
                END LOOP;
                IF na = 0 OR nb = 0 THEN
                    RETURN 0;
                END IF;
                RETURN s / (sqrt(na) * sqrt(nb));
            END;
            $$ LANGUAGE plpgsql IMMUTABLE;
        """))

async def run_tests_async():
    email = f"test_{get_random_string()}@example.com"
    password = "testpassword123"
    
    print("\n=== STARTING COMPREHENSIVE WORKMIND AI INTEGRATION TESTS ===")
    
    # Register the db function explicitly for testing
    await register_cosine_similarity()
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. Sign up user
        print("\n1. Testing Signup...")
        res = await client.post("/api/v1/auth/signup", json={"email": email, "password": password})
        assert res.status_code == 201, f"Signup failed: {res.text}"
        user_id = res.json()["id"]
        print(f"Signup successful! User ID: {user_id}")

        # 2. Login
        print("\n2. Testing Login...")
        res = await client.post("/api/v1/auth/login", data={"username": email, "password": password})
        assert res.status_code == 200, f"Login failed: {res.text}"
        token = res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        print("Login successful!")

        # 3. Create Project Context
        print("\n3. Testing Project Context Creation...")
        proj_payload = {
            "name": "Smart Farmer Project",
            "description": "Vue frontend crop diagnostic toolkit",
            "root_path": "c:/projects/smart-farmer"
        }
        res = await client.post("/api/v1/projects/", json=proj_payload, headers=headers)
        assert res.status_code == 201, f"Project creation failed: {res.text}"
        project_id = res.json()["id"]
        print(f"Project created! ID: {project_id}")

        # 4. Start Explicit Tracking Session
        print("\n4. Testing Session Start...")
        res = await client.post("/api/v1/sessions/start", json={"project_id": project_id}, headers=headers)
        assert res.status_code == 201, f"Session start failed: {res.text}"
        session_id = res.json()["id"]
        assert res.json()["status"] == "ACTIVE"
        print(f"Session started successfully! ID: {session_id}")

        # 5. Log User Activity Events during Active Session
        print("\n5. Testing Live Activity Events Logging...")
        now = datetime.now(timezone.utc)
        
        # Event 1: Focus App Switch
        ev1 = {
            "event_type": "APP_SWITCHED",
            "application": "Visual Studio Code",
            "process_name": "code.exe",
            "timestamp": (now - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
        }
        res = await client.post("/api/v1/activities/", json=ev1, headers=headers)
        assert res.status_code == 201, f"App Switch logging failed: {res.text}"
        
        # Event 2: File modified (Prisma debug)
        ev2 = {
            "event_type": "FILE_MODIFIED",
            "file_path": "c:/projects/smart-farmer/src/main.py",
            "file_name": "main.py",
            "timestamp": (now - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
        }
        res = await client.post("/api/v1/activities/", json=ev2, headers=headers)
        assert res.status_code == 201, f"File mod logging failed: {res.text}"
        print("Logged chronological live window switches and file modifications.")

        # 6. Retrieve Live Chronological Timeline Audits
        print("\n6. Testing Chronological Timeline retrieval...")
        res = await client.get("/api/v1/activities/timeline", headers=headers)
        assert res.status_code == 200
        timeline = res.json()
        assert len(timeline) >= 2, "Expected at least 2 events in timeline"
        print(f"Timeline retrieved successfully (Count: {len(timeline)} events).")

        # 7. Ingest Documents for RAG Semantic Matching
        print("\n7. Testing Document Ingestion...")
        file_content = (
            f"# Smart Farmer Diagnostic Logic - {get_random_string()}\n\n"
            "We integrated leaf-spot classification algorithms.\n"
            "Error: PyTorch initialization failed with missing CUDA drivers.\n"
            "This was resolved by switching to CPU execution fallback in settings.json.\n"
        )
        files = {
            "file": ("diagnostic-log.md", file_content.encode("utf-8"), "text/markdown")
        }
        data = {
            "project_id": project_id
        }
        res = await client.post("/api/v1/documents/ingest", files=files, data=data, headers=headers)
        assert res.status_code == 201, f"Ingestion failed: {res.text}"
        doc_id = res.json()["id"]
        print(f"Ingested document successfully! ID: {doc_id}")

        # 8. Test Context Reconstruction (AI Window Triggers)
        print("\n8. Testing Workflow Context Reconstruction...")
        res = await client.get("/api/v1/activities/reconstruct?hours=1", headers=headers)
        assert res.status_code == 200
        reconstruction = res.json()
        assert "workflow_summary" in reconstruction
        assert len(reconstruction["observed_facts"]) >= 2
        print(f"Context Reconstructed: {reconstruction['workflow_summary']}")

        # 9. AI Assistant RAG Query with Evidence Citations
        print("\n9. Testing RAG AI Assistant Chat...")
        chat_payload = {
            "message": "What is the error with leaf-spot diagnostic classification?",
            "conversation_id": None
        }
        res = await client.post("/api/v1/chat/", json=chat_payload, headers=headers)
        assert res.status_code == 200, f"Chat assistant query failed: {res.text}"
        chat_res = res.json()
        convo_id = chat_res["conversation_id"]
        print(f"AI Assistant Answer: {chat_res['answer']}")
        print(f"Citations: {[s['name'] for s in chat_res['sources']]}")
        assert len(chat_res["sources"]) >= 1, "Should cite matching document chunk"
        print("RAG query with citation grounded correctly.")

        # 10. End Tracking Session & Verify AI Work Summary Creation
        print("\n10. Testing Session End and Summarizer...")
        res = await client.post(f"/api/v1/sessions/{session_id}/end", headers=headers)
        assert res.status_code == 200, f"Session end failed: {res.text}"
        assert res.json()["status"] == "COMPLETED"
        
        # Verify Session details include summary text
        res = await client.get(f"/api/v1/sessions/{session_id}", headers=headers)
        assert res.status_code == 200
        details = res.json()
        assert details["summary"] is not None
        print(f"Session closed successfully! AI Work Summary: {details['summary']['summary_text']}")

        # 11. Test Privacy Purge commands
        print("\n11. Testing Privacy Purge Data command...")
        res = await client.post("/api/v1/privacy/purge", headers=headers)
        assert res.status_code == 200 or res.status_code == 204
        
        # Verify projects list is empty
        res = await client.get("/api/v1/projects/", headers=headers)
        assert res.status_code == 200
        assert len(res.json()) == 0
        print("Database purge verified successfully.")

    print("\n=== ALL COMPREHENSIVE WORKMIND AI INTEGRATION TESTS PASSED SUCCESSFULLY! ===")

if __name__ == "__main__":
    asyncio.run(run_tests_async())
