import os
import re
from sqlalchemy.orm import Session
from database import SessionLocal
from models import Video
from youtube_transcript_api import YouTubeTranscriptApi
import urllib.parse
import httpx
import json


def extract_video_id(url: str) -> str:
    parsed_url = urllib.parse.urlparse(url)
    if parsed_url.hostname in ('youtu.be', 'www.youtu.be'):
        return parsed_url.path[1:]
    if parsed_url.hostname in ('youtube.com', 'www.youtube.com'):
        if parsed_url.path == '/watch':
            p = urllib.parse.parse_qs(parsed_url.query)
            return p['v'][0]
        if parsed_url.path.startswith('/embed/'):
            return parsed_url.path.split('/')[2]
        if parsed_url.path.startswith('/v/'):
            return parsed_url.path.split('/')[2]
    return None

def fetch_youtube_title(video_id: str) -> str:
    # A simple way to get title without API key is using YouTube oEmbed
    try:
        url = f"https://www.youtube.com/oembed?url=http://www.youtube.com/watch?v={video_id}&format=json"
        response = httpx.get(url, timeout=10)
        if response.status_code == 200:
            return response.json().get("title", f"Video {video_id}")
    except Exception:
        pass
    return f"YouTube Video ({video_id})"

def process_video_task(video_id: int):
    db: Session = SessionLocal()
    video = db.query(Video).filter(Video.id == video_id).first()
    
    if not video:
        db.close()
        return

    try:
        yt_id = extract_video_id(video.url)
        if not yt_id:
            raise Exception("Invalid YouTube URL")

        # Update title if possible
        title = fetch_youtube_title(yt_id)
        video.title = title
        db.commit()

        # 1. Extract Transcript
        transcript_list = YouTubeTranscriptApi().list(yt_id)
        
        # Get the first available transcript (original language)
        transcript = list(transcript_list)[0]
        
        fetched_transcript = transcript.fetch()
        
        # NLP Heuristic Formatting
        sentences = []
        current_sentence = []
        
        for i, snippet in enumerate(fetched_transcript):
            text = snippet.text.replace('\n', ' ').strip()
            if not text: continue
            
            # Capitalize if it's the first word of a sentence
            if not current_sentence:
                text = text[0].upper() + text[1:]
            
            current_sentence.append(text)
            
            # Check gap to next snippet
            is_end_of_sentence = False
            if i < len(fetched_transcript) - 1:
                next_snippet = fetched_transcript[i+1]
                gap = next_snippet.start - (snippet.start + snippet.duration)
                if gap > 1.0:  # Pause longer than 1 second
                    is_end_of_sentence = True
            else:
                is_end_of_sentence = True
                
            # Or if the text already ends with punctuation
            if text[-1] in '.!?':
                is_end_of_sentence = True
                
            if is_end_of_sentence:
                sentence_str = " ".join(current_sentence)
                if not sentence_str[-1] in '.!?':
                    sentence_str += '.'
                sentences.append(sentence_str)
                current_sentence = []

        if current_sentence:
            sentence_str = " ".join(current_sentence)
            if not sentence_str[-1] in '.!?':
                sentence_str += '.'
            sentences.append(sentence_str)
            
        paragraphs = []
        for j in range(0, len(sentences), 5):
            paragraph = " ".join(sentences[j:j+5])
            paragraphs.append(paragraph)
            
        full_text = "\n\n".join(paragraphs)
        
        if not full_text.strip():
            raise Exception("Transcript is empty")

        # 2. Update DB
        video.status = "ready"
        video.text_content = full_text
        db.commit()

    except Exception as e:
        video.status = "error"
        video.error_message = str(e)
        db.commit()
    finally:
        db.close()
