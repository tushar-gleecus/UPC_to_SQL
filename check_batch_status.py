import os
import sys
from google import genai
from dotenv import load_dotenv

def check_status(job_id=None):
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("❌ GEMINI_API_KEY not found in environment.")
        return
        
    client = genai.Client(api_key=api_key)
    
    if not job_id:
        print("\n========================================")
        job_id = input("Enter Batch Job ID (e.g. batches/12345): ").strip()
        print("========================================\n")
        
    try:
        print(f"🔍 Fetching status for: {job_id}...")
        batch_job = client.batches.get(name=job_id)
        
        state = batch_job.state.name
        print(f"📊 Current Status: {state}")
        
        if state == 'JOB_STATE_SUCCEEDED':
            if batch_job.dest and batch_job.dest.file_name:
                out_file = batch_job.dest.file_name
                print(f"✅ Job succeeded! Output file ready: {out_file}")
                
                save_path = os.path.join(os.path.dirname(__file__), "output", "gemini_batch_output.jsonl")
                print(f"📥 Downloading results to {save_path}...")
                
                content = client.files.download(file=out_file)
                with open(save_path, "wb") as f:
                    f.write(content)
                    
                print(f"🎉 Download complete! You can now run Step 3 to convert to SQL.")
            else:
                print("⚠️ Job succeeded, but no output file was found in the destination.")
                
        elif state == 'JOB_STATE_FAILED':
            print(f"❌ Job failed! Error details: {batch_job.error}")
            
        elif state in ['JOB_STATE_PENDING', 'JOB_STATE_RUNNING']:
            print("⏳ Job is still processing. Please check back later.")
            
    except Exception as e:
        print(f"❌ Failed to check status: {e}")

if __name__ == "__main__":
    job = sys.argv[1] if len(sys.argv) > 1 else None
    check_status(job)
