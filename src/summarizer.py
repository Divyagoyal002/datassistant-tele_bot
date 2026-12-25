from dotenv import load_dotenv
from google import genai

load_dotenv(override=True)
client = genai.Client()  # reads GEMINI_API_KEY

def summarize(text):
    interaction = client.interactions.create(
        model="gemini-3.5-flash-lite",
        input=f"Summarize this text in 5 short bullet points:\n\n{text[:12000]}",
    )
    return interaction.output_text

if __name__ == "__main__":
    print(summarize("Web scraping is the automated extraction of data from websites."))