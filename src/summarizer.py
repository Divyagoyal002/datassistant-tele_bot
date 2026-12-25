from google import genai

client = genai.Client()  # reads GEMINI_API_KEY

prompt = """
Your Task : Summarize this text in 5 short bullet points.

Rules:
- make it sound as written by human professional.
- use appropriate jargons to make it sound technically professional.
- Do not use obvious special symbols that make it look like AI generated , for eg: '—' (long hyphen) 
"""

def summarize(text):
    interaction = client.interactions.create(
        model="gemini-3.5-flash-lite",
        input=f"{prompt}:\n\n{text[:12000]}",
    )
    return interaction.output_text

if __name__ == "__main__":
    print(summarize("Web scraping is the automated extraction of data from websites."))