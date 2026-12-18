import openai
import os
import re
import dotenv
import pandas as pd
from google import genai
dotenv.load_dotenv()

SECTION_DELIMITER = "---APPRAISAL---"
# Call chatgpt through an api
def generate_chatgpt_prompt_mini(property_info, price_info, feature_info):
    prompt = f"""
    You are a professional real estate market analyst specializing in MLS-based comparative market reports. 
    Your job is to create a detailed, appraisal-style report with comparing a subject property against multiple comparable sales. 
    Do not include any tables just include a summary and bullet points for each section.
    Follow the exact structure below:
    1. Size & Price Positioning
    2. Notable Feature Comparisons 
    3. Market Context & Value Implications
    4. Appraisal Perspective
    5. Summary
    Include bullet points for observations. Be precise in calculations.\n\n"""
    for idx, row in property_info.iterrows():
        prompt += f"Property {idx + 1}:\n"
        for key, value in row.items():
            prompt += f"{key}: {value} | "
        for key, value in price_info.iloc[idx].items():
            if key != 'Address':
                prompt += f"{key}: {value} | "
        for key, value in feature_info.iloc[idx].items():
            if key != 'Address':
                prompt += f"{key}: {value} | "
        prompt += "\n\n"
    prompt += f"Please produce the full appraisal-style comparison for the subject property: {property_info['Address'].iloc[0]} versus the other {len(property_info) - 1} properties. Follow the section structure exactly."
    return prompt

def generate_chatgpt_prompt_features(features_info):
    prompt = f"""
    For each of the following properties, write a list of features that are important to the properties.
    Each different feature type should be delimited by a | character. The feature types should be the same for each property.
    The feature types should be features that people would care about when buying a property. Do not include garage, bed/bath count information.
    """
    for idx, row in features_info.iterrows():
        prompt += f"Property {idx + 1}:\n"
        for key, value in row.items():
            prompt += f"{key}: {value} | "
        prompt += "\n\n"
    prompt += f"Please produce the list of features for the properties. Do not include any other text in your response."
    return prompt

# Calling chatgpt for feature comparisons
def get_feature_list(prompt):
    # openai.api_key = os.getenv("OPENAI_API_KEY")
    # response = openai.ChatCompletion.create(
    #     model="gpt-5",
    #     messages=[{"role": "user", "content": prompt}],
    # )
    # chatgpt_message = response.choices[0].message.content["content"]
    # print("Chatgpt message: ", chatgpt_message)
    chatgpt_message = prompt
    # Convert to dataframe
    feature_list = chatgpt_message.split("|")
    feature_list = [feature.strip() for feature in feature_list]
    # Loop through the first property
    feature_df = pd.DataFrame()
    curr_feature_df = pd.DataFrame()
    for feature in feature_list:
        parts = feature.split(":", 1)
        if len(parts) > 1:
            key = parts[0].strip()
            value = parts[1].strip()
            # If a new property starts, flush the previous one
            if key == "Address" and not curr_feature_df.empty and curr_feature_df.notna().any(axis=None):
                feature_df = pd.concat([feature_df, curr_feature_df], axis=0, ignore_index=True)
                curr_feature_df = pd.DataFrame(index=[0])
            curr_feature_df.loc[0, key] = value
    # flush the last one
    if not curr_feature_df.empty and curr_feature_df.notna().any(axis=None):
        feature_df = pd.concat([feature_df, curr_feature_df], axis=0, ignore_index=True)

    return feature_df
    

# Calling chatgpt mini with prompt
def call_chatgpt_mini(prompt):
    openai.api_key = os.getenv("OPENAI_API_KEY")
    response = openai.ChatCompletion.create(
        model="gpt-5-mini",
        messages=[{"role": "user", "content": prompt}],
    )
    chatgpt_message = response.choices[0].message.content["content"]
    return chatgpt_message

# Main function that will be called when the api is called in the backend
def get_chatgpt_response(property_info, price_info, feature_info):
# Calling chatgpt mini for main response
    feature_prompt = generate_chatgpt_prompt_features(feature_info)
    # Will be a dataframe with the features
    feature_df = get_feature_list(feature_prompt)
    # Get the overall prompt
    mini_prompt = generate_chatgpt_prompt_mini(property_info, price_info, feature_df)
    
    chat_response = call_chatgpt_mini(mini_prompt)
    # Call chatgpt
    return chat_response



NARRATIVE_MARKERS = [
    "---PRICE---",
    "---EXECUTIVE---",
    "---COMPARABLES---",
    "---CONTEXT---",
    "---MARKET---",
    "---VALUATION---",
    "---UP---",
    "---DOWN---",
    "---LIMITS---",
]


def build_gemini_appraisal_prompt(property_info, price_info, features_info):
    subject = property_info["Address"].iloc[0]
    prompt = f"""You are a real estate analyst pricing a subject property from its comparable sales.

The subject property is the FIRST property: {subject}.
Every later property is a comparable.

Decide one indicated market value for the subject. Use only comparables that have a sold price. Start from sold price per living square foot, give more weight to homes closest in living area and layout, and then adjust for meaningful feature differences such as beds, baths, pool, age, garage, and the remarks. Do not copy the asking price. Do not average every sale equally when some homes are much larger or smaller.

The report will show your price as the indicated market value and will draw a range of exactly $50,000 below it through $50,000 above it. Every later section must use this same price.

Write plain sentences. Do not use markdown, bullets, or asterisks.
Separate the sections with these markers on their own lines, in this order, and do not use the markers anywhere else:
---PRICE---
---EXECUTIVE---
---COMPARABLES---
---CONTEXT---
---MARKET---
---VALUATION---
---UP---
---DOWN---
---LIMITS---

---PRICE---
One integer in dollars, with no dollar sign and no commas. This is the indicated market value.

---EXECUTIVE---
One short paragraph on what the sold evidence suggests about the subject asking price compared with your indicated value.

---COMPARABLES---
One short paragraph on the similarities that make these homes a fair comparison.

---CONTEXT---
One short paragraph on the comparables that are less similar because they are larger or have a different layout. If every comparable is close in size, say so.

---MARKET---
One short paragraph on sale-to-list price and days on market. Distinguish the active subject from closed sales.

---VALUATION---
One paragraph explaining how you arrived at the indicated value from the sold comparables. Name the homes that mattered most, the price per square foot you relied on, and the feature adjustments that moved the price up or down.

---UP---
One feature per line that could support a higher price for the subject. Two to four lines.

---DOWN---
One feature per line that could support a lower price for the subject. Two to four lines.

---LIMITS---
One short paragraph stating this is a pricing discussion from the uploaded MLS reports, not a formal appraisal.

Property data:
"""
    for idx, row in property_info.iterrows():
        role = "SUBJECT" if idx == 0 else "COMPARABLE"
        prompt += f"\n{role} property {idx + 1}:\n"
        for key, value in row.items():
            prompt += f"{key}: {value} | "
        for key, value in price_info.iloc[idx].items():
            if key != "Address":
                prompt += f"{key}: {value} | "
        for key, value in features_info.iloc[idx].items():
            if key != "Address":
                prompt += f"{key}: {value} | "
        prompt += "\n"
    return prompt


def _parse_indicated_price(text):
    for match in re.finditer(r"([0-9][0-9,]*)", text or ""):
        value = int(match.group(1).replace(",", ""))
        if value >= 10000:
            return value
    return None


def _parse_cma_narrative(reply):
    pieces = [reply or ""]
    for marker in NARRATIVE_MARKERS:
        if marker not in pieces[-1]:
            pieces.append("")
            continue
        head, tail = pieces[-1].split(marker, 1)
        pieces[-1] = head.strip()
        pieces.append(tail.strip())
    while len(pieces) < 10:
        pieces.append("")
    upward = [line.strip(" -•\t") for line in pieces[7].splitlines() if line.strip()]
    downward = [line.strip(" -•\t") for line in pieces[8].splitlines() if line.strip()]
    price = _parse_indicated_price(pieces[1]) or _parse_indicated_price(pieces[0])
    return {
        "price": price,
        "executive": pieces[2],
        "comparables": pieces[3],
        "context": pieces[4],
        "market": pieces[5],
        "valuation": pieces[6],
        "upward": upward,
        "downward": downward,
        "limits": pieces[9],
    }


def generate_gemini_appraisal(property_info, price_info, features_info):
    empty = _parse_cma_narrative("")
    try:
        client = genai.Client(api_key=os.getenv("gemini_api_key"))
        prompt = build_gemini_appraisal_prompt(
            property_info, price_info, features_info
        )
        interaction = client.interactions.create(
            model="gemini-4-hydrogen",
            input=prompt,
        )
        reply = (interaction.output_text or "").strip()
        return _parse_cma_narrative(reply)
    except Exception as e:
        print("Error: ", e)
        return empty