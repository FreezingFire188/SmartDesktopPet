
import time
import os
import shutil
from src.core.memory_manager import MemoryManager

def test_memory_mechanism():
    # Setup clean db
    test_dir = "./test_chroma_db"
    if os.path.exists(test_dir):
        shutil.rmtree(test_dir)
    
    mm = MemoryManager(persist_directory=test_dir, collection_name="test_mem")
    
    # 1. Simulate Time Decay
    print("\n--- Testing Time Decay ---")
    
    # Mock time: 30 days ago
    past_time = time.time() - (30 * 86400)
    
    # Add old memory manually to inject timestamp
    mm.collection.add(
        documents=["User: I like apples\nAssistant: OK"],
        ids=["mem_old"],
        metadatas=[{
            "type": "episode", 
            "subject": "interaction", 
            "created_at": past_time,
            "last_accessed": past_time,
            "access_count": 1,
            "importance": 1
        }]
    )
    
    # Add new memory (now)
    mm.add_memory("User: I like bananas\nAssistant: OK", "episode", "interaction", importance=1)
    
    # Query
    results = mm.retrieve_relevant_memories("What do I like?", limit=2)
    output = []
    output.append("--- Testing Time Decay ---")
    for r in results:
        output.append(f"Content: {r['content'][:30]}... | Score: {r['score']:.4f}")
        
    # Expectation: Bananas > Apples because Apples is old
    
    # 2. Testing Reinforcement (Frequency)
    output.append("\n--- Testing Reinforcement ---")
    # Access "Apples" many times
    old_meta = mm.collection.get(ids=["mem_old"])["metadatas"][0]
    old_meta["access_count"] = 50 # Artificially boost frequency
    old_meta["last_accessed"] = time.time() # Refresh access time
    mm.collection.update(ids=["mem_old"], metadatas=[old_meta])
    
    results = mm.retrieve_relevant_memories("What do I like?", limit=2)
    for r in results:
        output.append(f"Content: {r['content'][:30]}... | Score: {r['score']:.4f}")

    # Expectation: Apples might overtake Bananas or at least close gap
    
    # 3. Testing Importance
    output.append("\n--- Testing Importance ---")
    mm.add_memory("User: My password is 123456\nAssistant: Unsafe!", "episode", "interaction", importance=5)
    
    results = mm.retrieve_relevant_memories("password", limit=1)
    for r in results:
        output.append(f"Content: {r['content'][:30]}... | Score: {r['score']:.4f}")

    # Write results to file
    with open("test_result.txt", "w") as f:
        f.write("\n".join(output))

    # Cleanup (ignore errors)
    try:
        shutil.rmtree(test_dir)
    except:
        pass

if __name__ == "__main__":
    try:
        test_memory_mechanism()
        print("\nTest Finished Successfully")
    except Exception as e:
        with open("test_result.txt", "w") as f:
            f.write(f"Test Failed: {e}")
        print(f"\nTest Failed: {e}")
