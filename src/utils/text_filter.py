import re
from typing import List

class ThinkingFilter:
    """
    Filters out <think>...</think> blocks from a text stream.
    """
    def __init__(self):
        self.buffer = ""
        self.in_think = False
        self.think_start = "<think>"
        self.think_end = "</think>"
        
    def process(self, chunk: str) -> str:
        """
        Process a chunk of text, returning the filtered text.
        """
        self.buffer += chunk
        result = ""
        
        while True:
            if not self.in_think:
                # Look for start tag
                start_idx = self.buffer.find(self.think_start)
                if start_idx != -1:
                    # Found start tag
                    # Output everything before it
                    result += self.buffer[:start_idx]
                    # Remove everything up to end of start tag
                    self.buffer = self.buffer[start_idx + len(self.think_start):]
                    self.in_think = True
                    # Continue to look for end tag in the rest of the buffer
                    continue
                else:
                    # No start tag found
                    # Check if we have a partial start tag at the end
                    partial_found = False
                    for i in range(1, len(self.think_start)):
                        # Check suffix of length i
                        suffix = self.buffer[-i:]
                        if self.think_start.startswith(suffix):
                            # Found a partial match at the end
                            # Output everything except the suffix
                            result += self.buffer[:-i]
                            self.buffer = suffix
                            partial_found = True
                            break
                    
                    if partial_found:
                        break
                    
                    # No partial match, output everything
                    result += self.buffer
                    self.buffer = ""
                    break
            else:
                # Inside think block, look for end tag
                end_idx = self.buffer.find(self.think_end)
                if end_idx != -1:
                    # Found end tag
                    # Remove everything up to end of end tag
                    self.buffer = self.buffer[end_idx + len(self.think_end):]
                    self.in_think = False
                    # Continue to look for start tag in the rest of the buffer
                    continue
                else:
                    # No end tag found
                    # We are in think block, so we generally discard everything
                    # BUT we must be careful not to discard a partial end tag
                    partial_found = False
                    for i in range(1, len(self.think_end)):
                        suffix = self.buffer[-i:]
                        if self.think_end.startswith(suffix):
                            # Found a partial match at the end
                            # Keep the suffix, discard the rest
                            self.buffer = suffix
                            partial_found = True
                            break
                    
                    if not partial_found:
                        self.buffer = ""
                    
                    # We output nothing while in think block
                    break
                    
        return result

    def flush(self) -> str:
        """
        Flush any remaining text in the buffer.
        If we are in think mode, we discard the buffer (assuming it's part of thinking).
        If not, we output it.
        """
        res = ""
        if not self.in_think:
            res = self.buffer
        
        self.buffer = ""
        self.in_think = False
        return res

class StopSequenceFilter:
    """
    Filters out content starting from any of the stop sequences.
    Designed for streaming: buffers partial matches.
    Once a stop sequence is found, it swallows everything after it.
    """
    def __init__(self, stop_sequences: List[str]):
        self.stop_sequences = stop_sequences
        self.buffer = ""
        self.triggered = False

    def process(self, chunk: str) -> str:
        if self.triggered:
            return ""
        
        self.buffer += chunk
        
        # Check if any stop sequence matches the buffer
        # We need to find the earliest match
        earliest_match_idx = -1
        
        for seq in self.stop_sequences:
            idx = self.buffer.find(seq)
            if idx != -1:
                if earliest_match_idx == -1 or idx < earliest_match_idx:
                    earliest_match_idx = idx
        
        if earliest_match_idx != -1:
            self.triggered = True
            # Return everything before the match
            result = self.buffer[:earliest_match_idx]
            self.buffer = "" # Discard the rest
            return result
        
        # Check for partial matches at the end
        # We need to keep enough buffer to cover the longest partial match
        max_partial_len = 0
        for seq in self.stop_sequences:
            # Optimization: only check if seq could match the end
            # We iterate backwards from len(seq)-1 down to 1
            for i in range(len(seq) - 1, 0, -1):
                if self.buffer.endswith(seq[:i]):
                    if i > max_partial_len:
                        max_partial_len = i
                    # Found the longest partial for this seq
                    break
        
        if max_partial_len > 0:
            # We have a partial match, keep the suffix
            result = self.buffer[:-max_partial_len]
            self.buffer = self.buffer[-max_partial_len:]
            return result
        else:
            # No partial match, output everything
            result = self.buffer
            self.buffer = ""
            return result

    def flush(self) -> str:
        if self.triggered:
            return ""
        res = self.buffer
        self.buffer = ""
        return res

class EmotionFilter:
    """
    Filters out emotion tags like [Happy], [Sad] from the stream.
    Collects them for side-effects (animations).
    """
    def __init__(self):
        self.buffer = ""
        self.emotions = []

    def process(self, chunk: str) -> str:
        self.buffer += chunk
        result_text = ""
        
        while True:
            start_idx = self.buffer.find("[")
            if start_idx == -1:
                result_text += self.buffer
                self.buffer = ""
                break
            
            # Found '[', output everything before it
            result_text += self.buffer[:start_idx]
            self.buffer = self.buffer[start_idx:]
            
            # Now buffer starts with '['
            end_idx = self.buffer.find("]")
            if end_idx != -1:
                # Found closing ']', extract tag
                tag = self.buffer[1:end_idx]
                # Simple validation: tags should be reasonably short and alphanumeric (allow _ and -)
                # Also verify it doesn't contain spaces to avoid false positives with normal text in brackets
                is_valid_tag = (len(tag) < 30 and 
                              all(c.isalnum() or c in "_-" for c in tag) and
                              " " not in tag)
                
                if is_valid_tag:
                    self.emotions.append(tag)
                    self.buffer = self.buffer[end_idx+1:]
                else:
                    # Not a valid tag, treat as normal text
                    result_text += "["
                    self.buffer = self.buffer[1:]
            else:
                # No closing ']', wait for more data
                # But if buffer gets too long, it's likely not a tag
                if len(self.buffer) > 20:
                    result_text += self.buffer[0]
                    self.buffer = self.buffer[1:]
                else:
                    break
        
        return result_text

    def get_emotions(self) -> list:
        ems = self.emotions
        self.emotions = []
        return ems

    def flush(self) -> str:
        res = self.buffer
        self.buffer = ""
        return res

def remove_think_tag(text: str) -> str:
    """
    Removes <think>...</think> content from a string.
    Handles multiline content.
    """
    pattern = r"<think>.*?</think>"
    return re.sub(pattern, "", text, flags=re.DOTALL)
