import sys
from youtube_transcript_api import YouTubeTranscriptApi

try:
    yt_id = "jNQXAC9IVRw" # Me at the zoo
    transcript_list = YouTubeTranscriptApi.list_transcripts(yt_id)
    for t in transcript_list:
        print(f"Found transcript in language: {t.language} ({t.language_code})")
        fetched = t.fetch()
        print(f"Length: {len(fetched)}")
        print(f"Type of snippet: {type(fetched[0])}")
        print(fetched[0])
        break
except Exception as e:
    print(f"Error: {e}")
