import sys
import os

# Add src to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.utils.text_filter import ThinkingFilter, StopSequenceFilter

def test_thinking_filter():
    print("Testing ThinkingFilter...")
    
    # Test case 1: Normal full block
    f = ThinkingFilter()
    assert f.process("Hello <think>thinking...</think> World") == "Hello  World"
    assert f.flush() == ""
    print("Test 1 Passed")
    
    # Test case 2: Split start tag
    f = ThinkingFilter()
    assert f.process("Hello <") == "Hello "
    assert f.process("th") == ""
    assert f.process("ink>") == ""
    assert f.process("thinking...") == ""
    assert f.process("</think>") == ""
    assert f.process(" World") == " World"
    print("Test 2 Passed")
    
    # Test case 3: Split end tag
    f = ThinkingFilter()
    assert f.process("<think>thinking") == ""
    assert f.process("</th") == ""
    assert f.process("ink>") == ""
    assert f.process("Done") == "Done"
    print("Test 3 Passed")
    
    # Test case 4: Partial tag at end but not a tag
    f = ThinkingFilter()
    assert f.process("This is <") == "This is "
    assert f.process("not a tag") == "<not a tag" 
    print("Test 4 Passed")

    # Test case 5: Real world simulation
    f = ThinkingFilter()
    chunks = ["Here is ", "the ans", "wer.\n", "<thi", "nk>\nI am", " think", "ing...\n", "</", "thi", "nk>\nHo", "pe that helps."]
    output = ""
    for c in chunks:
        output += f.process(c)
    output += f.flush()
    
    expected = "Here is the answer.\n\nHope that helps."
    if output == expected:
        print("Test 5 Passed")
    else:
        print(f"Test 5 Failed. Got: '{output}', Expected: '{expected}'")

def test_stop_filter():
    print("Testing StopSequenceFilter...")
    
    # Test 1: Simple Stop
    f = StopSequenceFilter(["User:", "用户:"])
    assert f.process("Hello world.\n") == "Hello world.\n"
    assert f.process("User: Hi") == ""
    assert f.process("More garbage") == ""
    assert f.flush() == ""
    print("Stop Test 1 Passed")
    
    # Test 2: Partial Match buffering
    f = StopSequenceFilter(["User:"])
    assert f.process("Hello U") == "Hello " # 'U' buffered
    assert f.process("ser") == "" # 'User' buffered
    assert f.process(":") == "" # Triggered!
    assert f.process(" abc") == ""
    print("Stop Test 2 Passed")
    
    # Test 3: False Alarm Partial
    f = StopSequenceFilter(["User:"])
    assert f.process("Hello U") == "Hello "
    assert f.process("niverse") == "Universe" # 'U' + 'niverse'
    print("Stop Test 3 Passed")

    # Test 4: Multiple Stop tokens
    f = StopSequenceFilter(["User:", "System:"])
    assert f.process("Hello System:") == "Hello "
    assert f.triggered == True
    print("Stop Test 4 Passed")

if __name__ == "__main__":
    test_thinking_filter()
    test_stop_filter()
