
import html
import math
import pandas as pd
import PyPDF2
import os
import re
import tempfile
from pathlib import Path
# Write DataFrames to PDF in minimal lines
from reportlab.lib.pagesizes import letter, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, ListFlowable, ListItem
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
from reportlab.platypus import Image, PageBreak
from reportlab.pdfgen import canvas as pdf_canvas
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.units import inch
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from fastapi import FastAPI, File, UploadFile, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uuid
import shutil
from typing import List, Dict, Any
import json
import uvicorn
from fastapi.middleware.cors import CORSMiddleware
from llm_api import generate_chatgpt_prompt_mini, generate_chatgpt_prompt_features, get_feature_list, generate_gemini_appraisal

def extract_property_type(file_path):
    with open(file_path, 'rb') as file:
        pdf_reader = PyPDF2.PdfReader(file)
        for page_num, page in enumerate(pdf_reader.pages):
            text = page.extract_text()
            if 'residential customer report' in text.lower():
                return "Residential"
            else:
                return "Rental"

def extract_property_info(file_path):
    """
    Extract property information from PDF text.
    Each MLS report contains the same phrases for basic property information, so use regex statements to extract basic information.

    Args:
        text (str): Extracted text from PDF
        
    Returns:
        dict: Dictionary containing extracted property information
    """
    rental_report = False
    try:
        with open(file_path, 'rb') as file:
            # Create PDF reader object
            pdf_reader = PyPDF2.PdfReader(file)

            property_result = []
            price_result = []
            features_result = []
            # Loop through each page of the PDF
            for page_num, page in enumerate(pdf_reader.pages):
                # Extract text from the page
                text = page.extract_text()
                # Check if the first line contains residentialcustomer report
                if 'residential customer report' in text.lower(): 
                    # Initialize dictionaries to store property and price information
                    property_info = {
                        'Address': None,
                        'Status': None,
                        'Subdivision': None,
                        'Year Built': None,
                        'Living Sq Ft': None,
                        'Total Sq Ft': None,
                        'Bedrooms': None,
                        'Bathrooms (Full)': None,
                        'Stories': None,
                        'Garage Spaces': None,
                        'Private Pool': None,
                        
                    }
                    features_info = {
                        'Address': None,
                        'Private Pool Description': None,
                        'Interior': None,
                        'Exterior': None,
                        'Public Remarks': None
                    }

                    price_info = {
                        'Address': None,
                        'List Price': None,
                        'List $/Sq Ft (Living)': None,
                        'Sold Price': None,
                        'Sold $/Sq Ft (Living)': None,
                        'DOM': None
                    }

                    lines = text.split('\n')
                    
                    # Iterate through each line of the text and extract the property and price information through regex statements
                    for line in lines:
                        if 'residential customer report' in line.lower():
                            address_match = re.search(r"report\s*(.*?)\s*(?:,|$)", line, re.IGNORECASE)
                            if address_match:
                                price_info['Address'] = address_match.group(1).strip()
                                property_info['Address'] = address_match.group(1).strip()
                                features_info['Address'] = address_match.group(1).strip()
                        if 'subdivision:' in line.lower():
                            subdivision_match = re.search(r'subdivision:\s*(.+)', line, re.IGNORECASE)
                            if subdivision_match:
                                property_info['Subdivision'] = subdivision_match.group(1).strip()
                        elif 'livsqft' in line.lower():
                            living_sq_ft_match = re.search(r'livsqft:\s*(.+)', line, re.IGNORECASE)
                            if living_sq_ft_match:
                                property_info['Living Sq Ft'] = living_sq_ft_match.group(1).strip()
                        elif 'sqft - total' in line.lower():
                            total_sq_ft_match = re.search(r'sqft - total:\s*(.+)', line, re.IGNORECASE)
                            if total_sq_ft_match:
                                property_info['Total Sq Ft'] = total_sq_ft_match.group(1).strip()
                        elif 'yr built' in line.lower():
                            year_built_match = re.search(r'yr built:\s*(.+)', line, re.IGNORECASE)
                            if year_built_match:
                                property_info['Year Built'] = year_built_match.group(1).strip()
                        elif 'baths - total' in line.lower():
                            baths_total_match = re.search(r'baths - total:\s*(.+)', line, re.IGNORECASE)
                            if baths_total_match:
                                property_info['Bathrooms (Full)'] = baths_total_match.group(1).strip()
                        elif 'total bedrooms' in line.lower():
                            total_bedrooms_match = re.search(r'total bedrooms:\s*(.+)', line, re.IGNORECASE)
                            if total_bedrooms_match:
                                property_info['Bedrooms'] = total_bedrooms_match.group(1).strip()
                        elif 'private pool description' in line.lower():
                            private_pool_description_match = re.search(r'private pool description:(.+)', line, re.IGNORECASE)
                            if private_pool_description_match:
                                features_info['Private Pool Description'] = private_pool_description_match.group(1).strip()
                        elif 'private pool' in line.lower():
                            private_pool_match = re.search(r'private pool:\s*(.+)', line, re.IGNORECASE)
                            if private_pool_match:
                                property_info['Private Pool'] = private_pool_match.group(1).strip()
                        elif 'stories' in line.lower():
                            stories_match = re.search(r'stories:\s*(.+)', line, re.IGNORECASE)
                            if stories_match:
                                property_info['Stories'] = stories_match.group(1).strip()
                        elif 'spaces' in line.lower():
                            garage_match = re.search(r'spaces:\s*(.+)', line, re.IGNORECASE)
                            if garage_match:
                                property_info['Garage Spaces'] = garage_match.group(1).strip()
                        elif 'orig lp' in line.lower():
                            # Extract list price between "orig lp:" and "list price/sqft:"
                            orig_lp_match = re.search(r"lp:\s+(.*?)\s+list price", line, re.IGNORECASE)
                            orig_sqft_match = re.search(r'list price/sqft:\s*(.+)', line, re.IGNORECASE)
                            if orig_lp_match:
                                price_info['List Price'] = orig_lp_match.group(1).strip()
                            if orig_sqft_match:
                                price_info['List $/Sq Ft (Living)'] = orig_sqft_match.group(1).strip()
                        elif 'sold price' in line.lower():
                            sold_price_match = re.search(r"sold price:\s+(.*?)\s+sold price sqft", line, re.IGNORECASE)
                            if sold_price_match:
                                price_info['Sold Price'] = sold_price_match.group(1).strip()
                            sold_price_sqft_match = re.search(r'sold price sqft:\s*(.+)', line, re.IGNORECASE)
                            if sold_price_sqft_match:
                                price_info['Sold $/Sq Ft (Living)'] = sold_price_sqft_match.group(1).strip()
                        elif 'days on market' in line.lower():
                            days_on_market_match = re.search(r'days on market:\s*(.+)', line, re.IGNORECASE)
                            if days_on_market_match:
                                price_info['DOM'] = days_on_market_match.group(1).strip()
                        elif 'st:' in line.lower():
                            status_match = re.search(r'st:\s+(.*?)\s+type', line, re.IGNORECASE)
                            if status_match:
                                property_info['Status'] = status_match.group(1).strip()
                        elif 'interior' in line.lower():
                            interior_match = re.search(r'interior:(.*)', line, re.IGNORECASE)
                            if interior_match:
                                features_info['Interior'] = interior_match.group(1).strip()
                        elif 'exterior' in line.lower():
                            exterior_match = re.search(r'exterior:(.*)', line, re.IGNORECASE)
                            if exterior_match:
                                features_info['Exterior'] = exterior_match.group(1).strip()
                        elif 'public remarks' in line.lower():
                            # Start collecting public remarks from this line
                            remarks_start = line.find(':') + 1 if ':' in line else 0
                            remarks_text = line[remarks_start:].strip()
                            
                            # Continue reading subsequent lines until we hit another section
                            line_index = lines.index(line) + 1
                            while line_index < len(lines):
                                next_line = lines[line_index].strip()
                                # Stop if we hit another section (usually starts with a field name and colon)
                                if (next_line and 
                                    any(keyword in next_line.lower() for keyword in 
                                        ['charles gale'])):
                                    break
                                if next_line:  # Only add non-empty lines
                                    remarks_text += ' ' + next_line
                                line_index += 1
                            
                            features_info['Public Remarks'] = remarks_text.strip()
                    property_result.append(property_info)
                    features_result.append(features_info)
                    price_result.append(price_info)
                # Process rental property report
                elif "rental customer report" in text.lower():
                    rental_report = True
                        # Initialize dictionaries to store property and price information
                    property_info = {
                        'Address': None,
                        'Status': None,
                        'Subdivision': None,
                        'Year Built': None,
                        'Living Sq Ft': None,
                        'Total Sq Ft': None,
                        'Bedrooms': None,
                        'Bathrooms (Full)': None,
                        'Stories': None,
                        'Garage Spaces': None,
                        'Private Pool': None,
                        
                    }
                    features_info = {
                        'Private Pool Description': None,
                        'Interior': None,
                        'Exterior': None,
                        'Public Remarks': None,
                         
                    }

                    price_info = {
                        'Address': None,
                        'List Price': None,
                        'List $/Sq Ft (Living)': None,
                        'Sold Price': None,
                        'Sold $/Sq Ft (Living)': None,
                        'DOM': None
                    }

                    lines = text.split('\n')
                    
                    # Iterate through each line of the text and extract the property and price information through regex statements
                    for line in lines:
                        if 'subdivision:' in line.lower():
                            subdivision_match = re.search(r'subdivision:\s*(.+)\s+front exposure', line, re.IGNORECASE)
                            if subdivision_match:
                                property_info['Subdivision'] = subdivision_match.group(1).strip()
                        elif 'sqft - living' in line.lower():
                            living_sq_ft_match = re.search(r'sqft - living:\s*(.+)\s+total units', line, re.IGNORECASE)
                            if living_sq_ft_match:
                                property_info['Living Sq Ft'] = living_sq_ft_match.group(1).strip()
                        elif 'sqft - total' in line.lower():
                            total_sq_ft_match = re.search(r'sqft - total:\s*(.+)\s+unit floor', line, re.IGNORECASE)
                            if total_sq_ft_match:
                                property_info['Total Sq Ft'] = total_sq_ft_match.group(1).strip()
                        elif 'year built' in line.lower():
                            year_built_match = re.search(r'year built:\s*(.+)\s+for sale', line, re.IGNORECASE)
                            if year_built_match:
                                property_info['Year Built'] = year_built_match.group(1).strip()
                        elif 'baths - total' in line.lower():
                            baths_total_match = re.search(r'baths - total:\s*(.+)\s+private pool', line, re.IGNORECASE)
                            if baths_total_match:
                                property_info['Bathrooms (Full)'] = baths_total_match.group(1).strip()
                            private_pool_match = re.search(r'private pool:\s*(.+)', line, re.IGNORECASE)
                            if private_pool_match:
                                property_info['Private Pool'] = private_pool_match.group(1).strip()
                        elif 'total bedrooms' in line.lower():
                            total_bedrooms_match = re.search(r'total bedrooms:\s*(.+)\s+governing', line, re.IGNORECASE)
                            if total_bedrooms_match:
                                property_info['Bedrooms'] = total_bedrooms_match.group(1).strip()
                        elif 'total floors in bldg' in line.lower():
                            stories_match = re.search(r'total floors in bldg:\s*(.+)', line, re.IGNORECASE)
                            if stories_match:
                                property_info['Stories'] = stories_match.group(1).strip()
                        elif 'garage spaces' in line.lower():
                            garage_match = re.search(r'garage spaces:\s*(.+)\s+membership', line, re.IGNORECASE)
                            if garage_match:
                                property_info['Garage Spaces'] = garage_match.group(1).strip()
                        elif 'orig. lp' in line.lower():
                            # Extract list price between "orig lp:" and "list price/sqft:"
                            status_match = re.search(r'st:\s+(.*?)\s+orig. lp', line, re.IGNORECASE)
                            if status_match:
                                property_info['Status'] = status_match.group(1).strip()
                        elif 'rental price' in line.lower():
                            address_match = re.search(r"report\s*(.*?)\s*(?:,|$)", line, re.IGNORECASE)
                            if address_match:
                                price_info['Address'] = address_match.group(1).strip()
                                property_info['Address'] = address_match.group(1).strip()
                                features_info['Address'] = address_match.group(1).strip()
                            sold_price_match = re.search(r"rental price:\s*(.+)", line, re.IGNORECASE)
                            if sold_price_match:
                                price_info['List Price'] = sold_price_match.group(1).strip()
                        elif 'days on market' in line.lower():
                            days_on_market_match = re.search(r'days on market:\s*(.+)', line, re.IGNORECASE)
                            if days_on_market_match:
                                price_info['DOM'] = days_on_market_match.group(1).strip()
                        elif 'interior features' in line.lower():
                            interior_match = re.search(r'interior features:(.*)', line, re.IGNORECASE)
                            if interior_match:
                                features_info['Interior'] = interior_match.group(1).strip()
                        elif 'exterior features' in line.lower():
                            exterior_match = re.search(r'exterior features:(.*)', line, re.IGNORECASE)
                            if exterior_match:
                                features_info['Exterior'] = exterior_match.group(1).strip()
                        elif 'public remarks' in line.lower():
                            # Start collecting public remarks from this line
                            remarks_start = line.find(':') + 1 if ':' in line else 0
                            remarks_text = line[remarks_start:].strip()
                            
                            # Continue reading subsequent lines until we hit another section
                            line_index = lines.index(line) + 1
                            while line_index < len(lines):
                                next_line = lines[line_index].strip()
                                # Stop if we hit another section (usually starts with a field name and colon)
                                if (next_line and 
                                    any(keyword in next_line.lower() for keyword in 
                                        ['charles gale'])):
                                    break
                                if next_line:  # Only add non-empty lines
                                    remarks_text += ' ' + next_line
                                line_index += 1
                            
                            features_info['Public Remarks'] = remarks_text.strip()
                    price_info['List $/Sq Ft (Living)'] = pd.to_numeric(price_info['List Price'].replace('$', '').replace(',', ''), errors='coerce') / pd.to_numeric(property_info['Living Sq Ft'].replace(',', ''), errors='coerce')
                    property_result.append(property_info)
                    features_result.append(features_info)
                    price_result.append(price_info)
            return property_result, price_result, features_result, rental_report
    
    except Exception as e:
        print(f"Error reading PDF file {file_path}: {e}")
        return None

def generate_chatgpt_prompt(property_info, price_info, features_info):
    prompt = f"""
    You are a professional real estate market analyst specializing in MLS-based comparative market reports. 
    Your job is to create a detailed, appraisal-style markdown report comparing a subject property against multiple comparable sales. 
    Follow the exact structure below:
    1. Size & Price Positioning
    2. Notable Feature Comparisons
    3. Market Context & Value Implications
    4. Appraisal Perspective
    5. Summary
    Include markdown tables for data and bullet points for observations. Be precise in calculations.\n\n"""
    for idx, row in property_info.iterrows():
        prompt += f"Property {idx + 1}:\n"
        for key, value in row.items():
            prompt += f"{key}: {value} | "
        for key, value in price_info.iloc[idx].items():
            if key != 'Address':
                prompt += f"{key}: {value} | "
        for key, value in features_info.iloc[idx].items():
            if key != 'Address':
                prompt += f"{key}: {value} | "
        prompt += "\n\n"
    prompt += f"Please produce the full appraisal-style comparison for the subject property: {property_info['Address'].iloc[0]} versus the other {len(property_info) - 1} properties. Follow the section structure exactly."
    return prompt



def _xml_text(value):
    return html.escape(str(value), quote=False)


def _append_narrative(story, text, style):
    """Draw each blank-line-separated paragraph without joining them."""
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", str(text)) if part.strip()]
    if not paragraphs and str(text).strip():
        paragraphs = [str(text).strip()]
    for paragraph in paragraphs:
        story.append(Paragraph(_xml_text(paragraph).replace("\n", "<br/>"), style))
        story.append(Spacer(1, 8))


def _blank(value):
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except TypeError:
        return False


def _number(value):
    if _blank(value):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    cleaned = re.sub(r"[^0-9.\-]", "", str(value))
    if cleaned in ("", ".", "-", "-."):
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _text_value(value, fallback=""):
    if _blank(value):
        return fallback
    return str(value).strip()


def _whole(value, fallback="—"):
    number = _number(value)
    if number is None:
        text = _text_value(value, fallback)
        return text or fallback
    if float(number).is_integer():
        return str(int(number))
    return f"{number:g}"


def _plain(value):
    text = str(value or "")
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    return text.replace("*", "")


def _clip(value, limit):
    text = " ".join(_plain(value).split())
    if len(text) <= limit:
        return text
    shortened = text[:limit].rsplit(" ", 1)[0].rstrip(".,;:")
    return f"{shortened}."


def _property_records(property_df, price_df, features_df):
    count = len(property_df.index)
    records = []
    for index in range(count):
        living = _number(_cell(property_df, index, "Living Sq Ft"))
        listed = _number(_cell(price_df, index, "List Price"))
        sold = _number(_cell(price_df, index, "Sold Price"))
        records.append({
            "address": _text_value(_cell(property_df, index, "Address"), "Property"),
            "short": " ".join(_text_value(_cell(property_df, index, "Address"), "Property").split()[:3]),
            "year": _whole(_cell(property_df, index, "Year Built")),
            "living": living,
            "total": _number(_cell(property_df, index, "Total Sq Ft")),
            "beds": _whole(_cell(property_df, index, "Bedrooms")),
            "baths": _whole(_cell(property_df, index, "Bathrooms (Full)")),
            "status": _text_value(_cell(property_df, index, "Status"), "Active" if index == 0 else "Closed"),
            "subdivision": _text_value(_cell(property_df, index, "Subdivision"), ""),
            "pool": _text_value(_cell(property_df, index, "Private Pool"), ""),
            "list": listed,
            "sold": sold,
            "dom": _number(_cell(price_df, index, "DOM")),
            "interior": _text_value(_cell(features_df, index, "Interior")),
            "exterior": _text_value(_cell(features_df, index, "Exterior")),
        })
    return records


def _cell(frame, index, column):
    if frame is None or column not in getattr(frame, "columns", []) or index >= len(frame.index):
        return None
    return frame.iloc[index][column]


def _value_inputs(records):
    """Select the closest closed sales for the comparison cards. The price comes from Gemini."""
    subject = records[0]
    sold = [item for item in records[1:] if item["sold"] and item["living"]]
    if subject["living"]:
        sold.sort(key=lambda item: abs(item["living"] - subject["living"]))
    return {
        "subject": subject,
        "sold": sold,
        "primary": sold[:2],
        "estimate": None,
        "low": None,
        "high": None,
    }


def _apply_predicted_price(info, price):
    info = dict(info)
    info["estimate"] = price
    info["low"] = None if price is None else price - 50000
    info["high"] = None if price is None else price + 50000
    return info


def _money(value):
    if value is None:
        return "—"
    return f"${value:,.0f}"


def _complete_narrative(narrative, records, info):
    subject = records[0]
    narrative = dict(narrative or {})
    if not narrative.get("executive"):
        if info["estimate"]:
            narrative["executive"] = (
                f"The comparable sales indicate {_money(info['estimate'])} for {subject['address']}. "
                f"The asking price of {_money(subject['list'])} should be reviewed against that range."
            )
        else:
            narrative["executive"] = (
                f"{subject['address']} is the subject property. A predicted price was not returned "
                "from the comparable sales."
            )
    if not narrative.get("comparables"):
        narrative["comparables"] = "The comparables were selected from the MLS reports uploaded with the subject property."
    if not narrative.get("context"):
        narrative["context"] = "Larger or differently configured homes are shown as neighborhood context rather than direct matches."
    if not narrative.get("market"):
        narrative["market"] = "Asking prices and closed prices are shown separately. Price per square foot uses living area."
    if not narrative.get("valuation"):
        if info["estimate"]:
            narrative["valuation"] = (
                f"The indicated value of {_money(info['estimate'])} comes from comparing the subject "
                "with the sold homes, weighting closer matches more heavily and adjusting for feature differences."
            )
        else:
            narrative["valuation"] = "A predicted price was not returned from the comparable sales."
    narrative["upward"] = narrative.get("upward") or ["Features reported only on the subject property"]
    narrative["downward"] = narrative.get("downward") or ["Differences in size, age, or condition versus the closest closed sales"]
    if not narrative.get("limits"):
        narrative["limits"] = (
            "This is a pricing discussion from the uploaded MLS reports, not a formal appraisal. "
            "Verify sale dates, condition, and concessions before relying on the range."
        )
    return narrative


class DesignedCmaReport:
    """Four-page comparative market report in the redesigned report layout."""

    INK = "#18343B"
    TEAL = "#126D69"
    DEEP = "#104D4D"
    MUTED = "#52676F"
    LINE = "#D9E4E3"
    PALE = "#EAF4F1"
    LIGHT = "#F4F7F7"
    WHITE = "#FFFFFF"
    AMBER = "#A75D16"
    SLATE = "#879EA6"

    def __init__(self, path, records, narrative, info, is_rental):
        self.records = records
        self.narrative = narrative
        self.info = info
        self.is_rental = is_rental
        self.canvas = pdf_canvas.Canvas(path, pagesize=letter)
        self.canvas.setTitle(f"Comparative Market Analysis | {records[0]['address']}")
        self.canvas.setAuthor("Property Comparison Report")
        self.width, self.height = letter
        self.margin = 42
        self.content_width = self.width - 2 * self.margin

    def save(self):
        self._executive_page()
        self._comparables_page()
        self._market_page()
        self._valuation_page()
        self.canvas.save()

    def _color(self, value):
        return colors.HexColor(value)

    def _rect(self, x, y, w, h, fill, stroke=None, radius=0):
        self.canvas.setFillColor(self._color(fill))
        self.canvas.setStrokeColor(self._color(stroke or fill))
        self.canvas.setLineWidth(0.65)
        top = self.height - y - h
        if radius:
            self.canvas.roundRect(x, top, w, h, radius, stroke=bool(stroke), fill=1)
        else:
            self.canvas.rect(x, top, w, h, stroke=bool(stroke), fill=1)

    def _line(self, x, y, x2, y2, stroke=None, width=0.7):
        self.canvas.setStrokeColor(self._color(stroke or self.LINE))
        self.canvas.setLineWidth(width)
        self.canvas.line(x, self.height - y, x2, self.height - y2)

    def _text(self, x, y, value, size=11, font="Helvetica", fill=None, align="left"):
        self.canvas.setFont(font, size)
        self.canvas.setFillColor(self._color(fill or self.INK))
        draw = {
            "left": self.canvas.drawString,
            "right": self.canvas.drawRightString,
            "center": self.canvas.drawCentredString,
        }[align]
        draw(x, self.height - y - size, str(value))

    def _paragraph(self, value, width, size=11, leading=None, fill=None):
        style = ParagraphStyle(
            "cma",
            fontName="Helvetica",
            fontSize=size,
            leading=leading or size * 1.42,
            textColor=self._color(fill or self.INK),
        )
        rich = _xml_text(_plain(value)).replace("\n", "<br/>")
        paragraph = Paragraph(rich, style)
        _, height = paragraph.wrap(width, self.height)
        return paragraph, height

    def _para(self, x, y, value, width, size=11, leading=None, fill=None):
        paragraph, height = self._paragraph(value, width, size, leading, fill)
        paragraph.drawOn(self.canvas, x, self.height - y - height)
        return height

    def _header(self, section_name):
        subject = self.records[0]
        place = subject["subdivision"] or "Property comparison"
        self._rect(0, 0, self.width, 7, self.TEAL)
        self._text(self.margin, 23, f"PROPERTY COMPARISON  /  {place.upper()[:42]}", 9, "Helvetica-Bold", self.TEAL)
        self._text(self.width - self.margin, 23, section_name.upper(), 9, "Helvetica-Bold", self.MUTED, "right")
        self._line(self.margin, 43, self.width - self.margin, 43)

    def _footer(self, page):
        self._line(self.margin, 744, self.width - self.margin, 744)
        self._text(self.margin, 753, "Source: MLS reports uploaded for this comparison.", 8, "Helvetica", self.MUTED)
        self._text(self.width - self.margin, 753, f"{page:02d} / 04", 9, "Helvetica-Bold", self.TEAL, "right")
        self._text(self.margin, 766, "Comparative market analysis  |  Not a formal appraisal", 8, "Helvetica", self.MUTED)
        self.canvas.showPage()

    def _psf(self, record, sold=False):
        amount = record["sold"] if sold else record["list"]
        if not amount or not record["living"]:
            return None
        return amount / record["living"]

    def _executive_page(self):
        subject = self.info["subject"]
        estimate = self.info["estimate"]
        low, high = self.info["low"], self.info["high"]
        self._header("Executive summary")
        self._text(self.margin, 61, "COMPARATIVE MARKET ANALYSIS", 10, "Helvetica-Bold", self.TEAL)
        self._text(self.margin, 80, subject["address"], 26, "Helvetica-Bold")
        subtitle = "  |  ".join(part for part in [subject["subdivision"], subject["status"]] if part)
        self._text(self.margin, 116, subtitle or "Subject property", 12, "Helvetica", self.MUTED)
        living = f"{subject['living']:,.0f} living sq ft" if subject["living"] else "Living area not reported"
        pool = "Private pool" if subject["pool"].lower() in ("yes", "y", "private") else subject["pool"]
        specs = "  /  ".join(part for part in [
            f"{subject['beds']} bedrooms" if subject["beds"] != "—" else "",
            f"{subject['baths']} baths" if subject["baths"] != "—" else "",
            living,
            pool,
        ] if part)
        self._text(self.margin, 142, specs, 11, "Helvetica-Bold")
        self._rect(self.margin, 168, self.content_width, 128, self.DEEP, radius=10)
        self._text(self.margin + 18, 184, "INDICATED MARKET VALUE", 10, "Helvetica-Bold", "#B8E1DA")
        self._text(self.margin + 18, 206, _money(estimate), 32, "Helvetica-Bold", self.WHITE)
        basis = "Predicted from the comparable sales" if estimate else "A predicted price was not returned"
        self._text(self.margin + 18, 258, basis, 10, "Helvetica", "#DBECE9")
        self._line(375, 188, 375, 276, "#518181")
        self._text(392, 190, "Current asking price", 10, "Helvetica", "#DBECE9")
        self._text(392, 210, _money(subject["list"]), 22, "Helvetica-Bold", self.WHITE)
        if estimate and subject["list"]:
            gap = subject["list"] - estimate
            relation = f"{_money(abs(gap))} {'above' if gap > 0 else 'below'} estimate"
            self._text(392, 250, relation, 10, "Helvetica-Bold", "#DBECE9")
        self._text(self.margin, 318, "Indicated value range", 13, "Helvetica-Bold")
        if subject["list"]:
            self._text(self.width - self.margin, 319, f"Asking price: {_money(subject['list'])}", 10, "Helvetica-Bold", self.AMBER, "right")
        if estimate:
            self._range_bar(370, low, estimate, high, subject["list"])
        else:
            self._para(self.margin, 348, "A predicted price was not returned, so a range could not be drawn.", self.content_width, 11, 15, self.MUTED)
        self._kpis(470)
        self._text(self.margin, 572, "What the evidence suggests", 16, "Helvetica-Bold")
        self._para(self.margin, 598, _clip(self.narrative["executive"], 340), self.content_width, 11, 15.5)
        self._rect(self.margin, 680, self.content_width, 48, self.PALE, radius=6)
        self._text(self.margin + 12, 688, "PRICING DISCUSSION", 9, "Helvetica-Bold", self.TEAL)
        self._para(
            self.margin + 12,
            704,
            f"Review {_money(estimate)} with the agent after verifying sale dates, condition, and current competition.",
            self.content_width - 24,
            10,
            13,
        )
        self._footer(1)

    def _range_bar(self, y, low, estimate, high, asking):
        left, right = self.margin + 16, self.width - self.margin - 16
        self._rect(left, y, right - left, 10, self.PALE, radius=5)
        self._line(left, y + 5, right, y + 5, "#92C8BE", 3)
        span = max(high - low, 1)
        def marker(amount):
            return left + (right - left) * min(1, max(0, (amount - low) / span))
        mid = marker(estimate)
        self._line(mid, y - 12, mid, y + 19, self.TEAL, 1.5)
        self.canvas.setFillColor(self._color(self.TEAL))
        self.canvas.circle(mid, self.height - (y + 5), 5, fill=1, stroke=0)
        if asking:
            ask = marker(asking)
            self._line(ask, y - 13, ask, y + 15, self.AMBER, 1.5)
        self._text(left, y + 24, _money(low), 10, "Helvetica-Bold", self.MUTED)
        self._text(mid, y + 24, _money(estimate), 10, "Helvetica-Bold", self.TEAL, "center")
        self._text(right, y + 24, _money(high), 10, "Helvetica-Bold", self.MUTED, "right")
        self._text(mid, y - 28, "Estimate", 9, "Helvetica-Bold", self.TEAL, "center")

    def _kpis(self, y):
        subject = self.info["subject"]
        estimate = self.info["estimate"]
        width = (self.content_width - 20) / 3
        if estimate and subject["list"]:
            gap = (subject["list"] - estimate) / estimate
            ask_value = f"{gap:+.1%}"
        else:
            ask_value = "—"
        closed_dom = [item["dom"] for item in self.records[1:] if item["dom"] is not None]
        median_dom = "—"
        if closed_dom:
            ordered = sorted(closed_dom)
            midpoint = len(ordered) // 2
            if len(ordered) % 2:
                middle = ordered[midpoint]
            else:
                middle = (ordered[midpoint - 1] + ordered[midpoint]) / 2
            median_dom = f"{middle:.0f}" if float(middle).is_integer() else f"{middle:.1f}"
        subject_dom = f"{subject['dom']:.0f}" if subject["dom"] is not None else "—"
        cards = [
            ("ASK VS ESTIMATE", ask_value, "Relative to indicated value"),
            ("DAYS ON MARKET", subject_dom, f"Closed comp median: {median_dom} days"),
            ("COMPARABLE SALES", str(len(self.info["sold"])), f"{len(self.info['primary'])} closest matches"),
        ]
        for index, (label, value, detail) in enumerate(cards):
            x = self.margin + index * (width + 10)
            self._rect(x, y, width, 78, self.LIGHT, self.LINE, 7)
            self._text(x + 12, y + 10, label, 8, "Helvetica-Bold", self.MUTED)
            self._text(x + 12, y + 26, value, 18, "Helvetica-Bold")
            self._para(x + 12, y + 52, detail, width - 24, 8.5, 11, self.MUTED)

    def _comparables_page(self):
        self._header("Comparable properties")
        self._text(self.margin, 61, "01  /  PROPERTY MATCH", 9, "Helvetica-Bold", self.TEAL)
        self._text(self.margin, 78, "Which homes are most comparable?", 22, "Helvetica-Bold")
        self._para(self.margin, 108, "The closest matches are prioritized by living area. Larger or less similar homes are neighborhood context.", self.content_width, 10.5, 14, self.MUTED)
        primary = self.info["primary"]
        self._text(self.margin, 150, "PRIMARY COMPARABLES", 10, "Helvetica-Bold", self.TEAL)
        if not primary:
            self._para(self.margin, 172, "No closed sale included both a sold price and living area.", self.content_width, 11, 15)
            card_bottom = 210
        else:
            card_width = (self.content_width - 12) / max(len(primary), 1)
            for index, item in enumerate(primary[:2]):
                x = self.margin + index * (card_width + 12)
                self._rect(x, 168, card_width, 118, self.PALE, self.LINE, 8)
                self._text(x + 12, 178, f"0{index + 1}  /  CLOSEST MATCH", 9, "Helvetica-Bold", self.TEAL)
                self._text(x + 12, 196, item["short"], 14, "Helvetica-Bold")
                self._text(x + 12, 218, _money(item["sold"]), 20, "Helvetica-Bold")
                psf = self._psf(item, sold=True)
                if psf:
                    self._text(x + card_width - 12, 226, f"${psf:,.2f}/sq ft", 10, "Helvetica-Bold", self.TEAL, "right")
                self._text(x + 12, 252, f"{item['living']:,.0f} sq ft  /  {item['beds']} beds  /  {item['baths']} baths", 10, "Helvetica")
                if item["living"] and self.info["subject"]["living"]:
                    diff = item["living"] - self.info["subject"]["living"]
                    relation = f"{abs(diff):,.0f} sq ft {'smaller' if diff < 0 else 'larger'} than subject"
                    self._text(x + 12, 268, relation, 9, "Helvetica", self.MUTED)
            card_bottom = 300
        self._text(self.margin, card_bottom + 8, "Property characteristics", 14, "Helvetica-Bold")
        rows = []
        for item in self.records[:6]:
            rows.append([
                item["short"],
                item["year"],
                f"{item['living']:,.0f}" if item["living"] else "—",
                f"{item['total']:,.0f}" if item["total"] else "—",
                item["beds"],
                item["baths"],
                item["status"],
            ])
        columns = [("Property", 168, "left"), ("Built", 52, "right"), ("Living\nsq ft", 70, "right"), ("Total\nsq ft", 70, "right"), ("Beds", 48, "right"), ("Baths", 62, "right"), ("Status", 58, "right")]
        table_bottom = self._table(card_bottom + 32, columns, rows, highlight=(0,), row_height=28)
        self._text(self.margin, table_bottom + 16, "Shared characteristics", 14, "Helvetica-Bold")
        shared_height = self._para(self.margin, table_bottom + 36, _clip(self.narrative["comparables"], 280), self.content_width, 10.5, 14.5)
        context_y = table_bottom + 52 + shared_height
        if context_y < 700:
            self._text(self.margin, context_y, "Context comparables", 14, "Helvetica-Bold")
            self._para(self.margin, context_y + 20, _clip(self.narrative["context"], 280), self.content_width, 10.5, 14.5)
        self._footer(2)

    def _market_page(self):
        self._header("Pricing and market analysis")
        self._text(self.margin, 61, "02  /  MARKET EVIDENCE", 9, "Helvetica-Bold", self.TEAL)
        self._text(self.margin, 78, "Pricing and market time", 22, "Helvetica-Bold")
        self._para(self.margin, 108, "Asking and closed prices are kept separate. Price per square foot uses living area.", self.content_width, 10.5, 14, self.MUTED)
        shown = self.records[:5]
        psf_values = []
        for item in shown:
            psf_values.append(self._psf(item, sold=item is not self.records[0] and item["sold"]))
        max_psf = max([value for value in psf_values if value] or [1])
        max_dom = max([item["dom"] or 0 for item in shown] or [1])
        panel_width = (self.content_width - 14) / 2
        panels = [
            ("Price per sq ft", "Subject ask vs. closed sales", max_psf * 1.15, lambda item: self._psf(item, sold=item is not self.records[0] and bool(item["sold"])), lambda value: f"${value:,.0f}"),
            ("Days on market", "Active listing vs. closed sales", max(max_dom * 1.15, 1), lambda item: item["dom"], lambda value: f"{value:.0f} d"),
        ]
        chart_y = 150
        chart_height = 78 + len(shown) * 28
        for index, (title, detail, maximum, reader, formatter) in enumerate(panels):
            x = self.margin + index * (panel_width + 14)
            self._rect(x, chart_y, panel_width, chart_height, self.WHITE, self.LINE, 7)
            self._text(x + 12, chart_y + 10, title, 14, "Helvetica-Bold")
            self._text(x + 12, chart_y + 30, detail, 9, "Helvetica", self.MUTED)
            for row, item in enumerate(shown):
                y = chart_y + 50 + row * 28
                value = reader(item)
                self._text(x + 12, y, item["short"], 9, "Helvetica-Bold" if row == 0 else "Helvetica")
                self._text(x + panel_width - 12, y, "—" if value is None else formatter(value), 9, "Helvetica-Bold", self.TEAL if row == 0 else self.MUTED, "right")
                bar_width = panel_width - 24
                self._rect(x + 12, y + 14, bar_width, 6, self.LIGHT, radius=3)
                if value and maximum:
                    self._rect(x + 12, y + 14, bar_width * min(value / maximum, 1), 6, self.TEAL if row == 0 else self.SLATE, radius=3)
        self._text(self.margin, chart_y + chart_height + 14, "Transaction comparison", 14, "Helvetica-Bold")
        rows = []
        for item in shown:
            sold_ratio = f"{item['sold'] / item['list']:.1%}" if item["sold"] and item["list"] else "—"
            rows.append([
                item["short"],
                _money(item["list"]),
                _money(item["sold"]),
                f"${self._psf(item):,.2f}" if self._psf(item) else "—",
                f"${self._psf(item, sold=True):,.2f}" if self._psf(item, sold=True) else "—",
                sold_ratio,
                f"{item['dom']:.0f}" if item["dom"] is not None else "—",
            ])
        columns = [("Property", 120, "left"), ("List price", 78, "right"), ("Sold price", 78, "right"), ("List\n$/sq ft", 62, "right"), ("Sold\n$/sq ft", 62, "right"), ("Sold /\nlist", 58, "right"), ("DOM", 40, "right")]
        table_bottom = self._table(chart_y + chart_height + 36, columns, rows, highlight=(0,), row_height=26)
        if table_bottom < 690:
            self._text(self.margin, table_bottom + 14, "Market observations", 14, "Helvetica-Bold")
            self._para(self.margin, table_bottom + 34, _clip(self.narrative["market"], 320), self.content_width, 10.5, 14.5)
        self._footer(3)

    def _valuation_page(self):
        info = self.info
        self._header("Valuation justification")
        self._text(self.margin, 61, "03  /  VALUE CONCLUSION", 9, "Helvetica-Bold", self.TEAL)
        self._text(self.margin, 78, "How the estimate was derived", 22, "Helvetica-Bold")
        self._para(self.margin, 108, "The indicated value is predicted from the sold comparables and their features. The discussion range is $50,000 on either side of that price.", self.content_width, 10.5, 14, self.MUTED)
        self._rect(self.margin, 150, self.content_width, 78, self.DEEP, radius=8)
        self._text(self.margin + 16, 162, "INDICATED MARKET VALUE", 9, "Helvetica-Bold", "#B8E1DA")
        self._text(self.margin + 16, 184, _money(info["estimate"]), 22, "Helvetica-Bold", self.WHITE)
        self._text(self.margin + 16, 214, "Predicted from the comparable sales, adjusted for size and features", 9, "Helvetica", "#DBECE9")
        self._text(self.margin, 248, "Why this price", 14, "Helvetica-Bold")
        groups = [
            ("Potential upward support", self.narrative["upward"][:4], self.PALE, self.TEAL),
            ("Potential downward pressure", self.narrative["downward"][:4], self.LIGHT, self.MUTED),
        ]
        column_width = (self.content_width - 12) / 2
        text_width = column_width - 40
        box_height = 56
        for _, items, _, _ in groups:
            content_height = 48
            for item in items:
                _, item_height = self._paragraph(item, text_width, 10, 13)
                content_height += item_height + 8
            box_height = max(box_height, content_height)
        range_block = 78
        limits_block = 46
        prose_room = max(32, 730 - 270 - 16 - 22 - box_height - 18 - range_block - 14 - limits_block)
        valuation = _clip(self.narrative["valuation"], 460)
        _, prose_height = self._paragraph(valuation, self.content_width, 10.7, 15)
        while valuation and prose_height > prose_room and len(valuation) > 40:
            valuation = _clip(valuation, max(40, int(len(valuation) * 0.8)))
            _, prose_height = self._paragraph(valuation, self.content_width, 10.7, 15)
        self._para(self.margin, 270, valuation, self.content_width, 10.7, 15)
        factor_y = 286 + prose_height
        self._text(self.margin, factor_y, "Factors considered", 14, "Helvetica-Bold")
        factor_y += 22
        for index, (title, items, background, bullet) in enumerate(groups):
            x = self.margin + index * (column_width + 12)
            self._rect(x, factor_y, column_width, box_height, background, self.LINE, 7)
            self._text(x + 12, factor_y + 12, title, 12, "Helvetica-Bold", self.TEAL if index == 0 else self.INK)
            item_y = factor_y + 36
            for item in items:
                self.canvas.setFillColor(self._color(bullet))
                self.canvas.circle(x + 16, self.height - (item_y + 6), 2, stroke=0, fill=1)
                item_y += self._para(x + 24, item_y, item, text_width, 10, 13) + 8
        range_y = factor_y + box_height + 16
        self._text(self.margin, range_y, "Recommended discussion range", 14, "Helvetica-Bold")
        if info["low"] and info["high"]:
            self._text(self.margin, range_y + 24, f"{_money(info['low'])}  –  {_money(info['high'])}", 20, "Helvetica-Bold", self.TEAL)
        self._para(self.margin, range_y + 54, f"The indicated value of {_money(info['estimate'])} is a starting point for an agent-led pricing discussion, not a guaranteed sale price.", self.content_width, 10.5, 14)
        self._footer(4)

    def _table(self, y, columns, rows, highlight=(), row_height=30):
        header_height = 32
        total_width = sum(width for _, width, _ in columns) or 1
        scale = self.content_width / total_width
        columns = [(label, width * scale, align) for label, width, align in columns]
        self._rect(self.margin, y, self.content_width, header_height, self.DEEP)
        x = self.margin
        for label, width, align in columns:
            for line_index, line in enumerate(label.split("\n")):
                anchor = x + 8 if align == "left" else x + width - 8
                self._text(anchor, y + 5 + line_index * 11, line, 8, "Helvetica-Bold", self.WHITE, align)
            x += width
        y += header_height
        for index, row in enumerate(rows):
            background = self.PALE if index in highlight else (self.WHITE if index % 2 == 0 else self.LIGHT)
            self._rect(self.margin, y, self.content_width, row_height, background)
            self._line(self.margin, y + row_height, self.width - self.margin, y + row_height)
            x = self.margin
            for column_index, (value, (_, width, align)) in enumerate(zip(row, columns)):
                anchor = x + 8 if align == "left" else x + width - 8
                weight = "Helvetica-Bold" if column_index == 0 or index in highlight else "Helvetica"
                fill = self.TEAL if index in highlight else self.INK
                self._text(anchor, y + (row_height - 10) / 2, value, 9, weight, fill, align)
                x += width
            y += row_height
        return y


def write_designed_cma(path, property_df, price_df, features_df, is_rental):
    records = _property_records(property_df, price_df, features_df)
    if not records:
        raise ValueError("No property data was available for the report")
    info = _apply_predicted_price(_value_inputs(records), None)
    narrative = generate_gemini_appraisal(property_df, price_df, features_df)
    info = _apply_predicted_price(info, narrative.get("price"))
    narrative = _complete_narrative(narrative, records, info)
    DesignedCmaReport(path, records, narrative, info, is_rental).save()
    return [
        narrative["executive"],
        narrative["comparables"],
        narrative["market"],
        narrative["valuation"],
    ]


def _header_markup(value):
    """Break headers on spaces so words stay intact."""
    return _xml_text(value).replace(" ", "<br/>")


def _longest_token_width(value, font_name, font_size):
    tokens = re.findall(r"\S+", str(value)) or [""]
    return max(stringWidth(token, font_name, font_size) for token in tokens)


def _column_widths(headers, body_rows, available_width, font_size):
    """Size each column to its longest whole word, then use leftover page width.

    Returns None when the longest words cannot fit at this font size.
    """
    pad = 14
    body_font = "Helvetica"
    header_font = "Helvetica-Bold"
    preferred = []
    minimums = []
    for index, header in enumerate(headers):
        values = [header] + [row[index] for row in body_rows]
        longest = max(
            max(_longest_token_width(value, body_font, font_size),
                _longest_token_width(value, header_font, font_size))
            for value in values
        )
        minimum = longest + pad
        header_width = stringWidth(str(header), header_font, font_size) + pad
        if str(header).strip().lower() == "address":
            preferred.append(max(minimum, 2.15 * inch))
        else:
            preferred.append(max(minimum, min(header_width, 1.2 * inch)))
        minimums.append(minimum)

    if sum(minimums) > available_width:
        return None

    if sum(preferred) <= available_width:
        leftover = available_width - sum(preferred)
        address_index = next(
            (i for i, header in enumerate(headers) if str(header).strip().lower() == "address"),
            0,
        )
        preferred[address_index] += leftover * 0.55
        others = [i for i in range(len(preferred)) if i != address_index]
        share = (leftover * 0.45) / max(len(others), 1)
        for index in others:
            preferred[index] += share
        return preferred

    extra = available_width - sum(minimums)
    flex = [max(0.0, preferred[i] - minimums[i]) for i in range(len(preferred))]
    flex_total = sum(flex) or 1.0
    return [minimums[i] + extra * (flex[i] / flex_total) for i in range(len(flex))]


def _comparison_table(frame, headers, body_rows):
    """Build a comparison table that wraps on word boundaries."""
    teal = colors.HexColor("#0f766e")
    subject = colors.HexColor("#ccfbf1")
    alt_row = colors.HexColor("#f8fafc")
    grid = colors.HexColor("#cbd5e1")
    ink = colors.HexColor("#134e4a")

    widths = None
    font_size = 8
    for font_size in (9, 8, 7):
        widths = _column_widths(headers, body_rows, frame.width, font_size)
        if widths is not None:
            break
    if widths is None:
        font_size = 7
        widths = _column_widths(headers, body_rows, frame.width * 2, font_size)
        scale = frame.width / sum(widths)
        widths = [width * scale for width in widths]

    header_style = ParagraphStyle(
        "ComparisonHeader",
        fontName="Helvetica-Bold",
        fontSize=font_size,
        leading=font_size + 2,
        alignment=TA_CENTER,
        textColor=colors.white,
        splitLongWords=0,
    )
    value_style = ParagraphStyle(
        "ComparisonValue",
        fontName="Helvetica",
        fontSize=font_size,
        leading=font_size + 3,
        alignment=TA_CENTER,
        textColor=ink,
        splitLongWords=0,
    )
    address_style = ParagraphStyle(
        "ComparisonAddress",
        parent=value_style,
        alignment=TA_LEFT,
        fontName="Helvetica-Bold",
    )

    address_index = next(
        (i for i, header in enumerate(headers) if str(header).strip().lower() == "address"),
        0,
    )
    data = [[Paragraph(_header_markup(header), header_style) for header in headers]]
    for row in body_rows:
        wrapped = []
        for index, cell in enumerate(row):
            style = address_style if index == address_index else value_style
            wrapped.append(Paragraph(_xml_text(cell), style))
        data.append(wrapped)

    table = Table(data, colWidths=widths, repeatRows=1)
    style_commands = [
        ("BACKGROUND", (0, 0), (-1, 0), teal),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, 1), (-1, 1), subject),
        ("TEXTCOLOR", (0, 1), (-1, -1), ink),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.4, grid),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("ALIGN", (address_index, 1), (address_index, -1), "LEFT"),
    ]
    if len(body_rows) > 1:
        style_commands.append(
            ("ROWBACKGROUNDS", (0, 2), (-1, -1), [colors.white, alt_row])
        )
    table.setStyle(TableStyle(style_commands))
    return table


def _chart_label(address):
    parts = str(address).split()
    if len(parts) <= 2:
        return str(address)
    return " ".join(parts[:2]) + "\n" + " ".join(parts[2:])


def _dollar_axis(value, _position):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return f"${value:,.0f}"


def _save_bar_chart(path, labels, series, ylabel, title):
    """Draw a comparison chart with large type and intact address labels."""
    fig, ax = plt.subplots(figsize=(12.5, 6.8), dpi=160)
    fig.patch.set_facecolor("white")
    count = len(labels)
    width = 0.36 if len(series) > 1 else 0.55
    positions = list(range(count))
    peak = 0
    for index, (name, values, color) in enumerate(series):
        offset = (index - (len(series) - 1) / 2) * width
        bars = ax.bar(
            [position + offset for position in positions],
            values,
            width * 0.92,
            label=name,
            color=color,
            zorder=3,
        )
        if bars:
            bars[0].set_edgecolor("#134e4a")
            bars[0].set_linewidth(2)
        for bar in bars:
            height = bar.get_height()
            if height is None or height != height:
                continue
            peak = max(peak, height)
            ax.annotate(
                f"${height:,.0f}",
                xy=(bar.get_x() + bar.get_width() / 2, height),
                xytext=(0, 5),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=12,
                color="#134e4a",
            )

    ax.set_title(title, fontsize=20, fontweight="bold", pad=16, color="#134e4a")
    ax.set_ylabel(ylabel, fontsize=15, color="#134e4a")
    ax.set_xticks(positions)
    rotation = 0 if count <= 4 else 18
    alignment = "center" if rotation == 0 else "right"
    ax.set_xticklabels(
        [_chart_label(label) for label in labels],
        fontsize=13,
        rotation=rotation,
        ha=alignment,
    )
    ax.tick_params(axis="y", labelsize=13)
    ax.yaxis.set_major_formatter(FuncFormatter(_dollar_axis))
    if peak:
        ax.set_ylim(0, peak * 1.2)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#94a3b8")
    ax.spines["bottom"].set_color("#94a3b8")
    ax.grid(axis="y", linestyle="--", linewidth=0.6, color="#cbd5e1", zorder=0)
    ax.legend(fontsize=13, frameon=False, loc="upper right")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.text(
        0.5,
        0.01,
        "Outlined bar is the subject property",
        ha="center",
        fontsize=12,
        color="#0f766e",
    )
    fig.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def _to_number(series):
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce")
    cleaned = (
        series.astype(str)
        .str.replace("$", "", regex=False)
        .str.replace(",", "", regex=False)
        .replace({"None": None, "nan": None, "": None})
    )
    return pd.to_numeric(cleaned, errors="coerce")


def generate_graphs(combined_df_price, is_rental):
    # Clean data by removing None values and converting to numeric
    if is_rental:
        try:
            df_clean = combined_df_price.copy()
            # Convert price columns to numeric, removing $ and commas
            df_clean['List Price'] = _to_number(df_clean['List Price'])
            df_clean['List $/Sq Ft (Living)'] = _to_number(df_clean['List $/Sq Ft (Living)'])
            
            # Remove rows where both values are None/NaN
            df_clean = df_clean.dropna(subset=['List Price'])
            # Filter for properties with both list and sold prices
            valid_data = df_clean.dropna(subset=['List Price'])

            if not valid_data.empty:
                _save_bar_chart(
                    os.path.join(temp_dir, 'list_price_vs_sold_price.png'),
                    valid_data['Address'].tolist(),
                    [('List Price', valid_data['List Price'].tolist(), '#0f766e')],
                    'Price ($/Month)',
                    'Rental Price Comparison',
                )
                

            valid_sqft_data = df_clean.dropna(subset=['List $/Sq Ft (Living)'])
            if not valid_sqft_data.empty:
                _save_bar_chart(
                    os.path.join(temp_dir, 'list_price_sqft_vs_sold_price_sqft.png'),
                    valid_sqft_data['Address'].tolist(),
                    [('List $/Sq Ft', valid_sqft_data['List $/Sq Ft (Living)'].tolist(), '#14b8a6')],
                    'Price per Square Foot',
                    'List Price per Square Foot',
                )
        except Exception as e:
            print(f"Error generating rental graphs: {e}")
            return None
    else:
        try:
            df_clean = combined_df_price.copy()

            # Convert price columns to numeric, removing $ and commas
            for column in ['List Price', 'Sold Price', 'List $/Sq Ft (Living)', 'Sold $/Sq Ft (Living)']:
                df_clean[column] = _to_number(df_clean[column])

            # Remove rows where both values are None/NaN
            df_clean = df_clean.dropna(subset=['List Price', 'Sold Price'], how='all')


            # Filter for properties with both list and sold prices
            valid_data = df_clean

            if not valid_data.empty:
                _save_bar_chart(
                    os.path.join(temp_dir, 'list_price_vs_sold_price.png'),
                    valid_data['Address'].tolist(),
                    [
                        ('List Price', valid_data['List Price'].tolist(), '#0f766e'),
                        ('Sold Price', valid_data['Sold Price'].tolist(), '#f59e0b'),
                    ],
                    'Price ($)',
                    '',
                )
                

            valid_sqft_data = df_clean.dropna(subset=['List $/Sq Ft (Living)', 'Sold $/Sq Ft (Living)'], how='all')

            if not valid_sqft_data.empty:
                _save_bar_chart(
                    os.path.join(temp_dir, 'list_price_sqft_vs_sold_price_sqft.png'),
                    valid_sqft_data['Address'].tolist(),
                    [
                        ('List $/Sq Ft', valid_sqft_data['List $/Sq Ft (Living)'].tolist(), '#0f766e'),
                        ('Sold $/Sq Ft', valid_sqft_data['Sold $/Sq Ft (Living)'].tolist(), '#fb923c'),
                    ],
                    'Price per Square Foot',
                    '',
                )
        except Exception as e:
            print(f"Error generating graphs: {e}")
            return None


def cleanup_temp_files():
    """Clean up all temporary files except the final report"""
    try:
        # Clean up uploaded PDFs
        for file_info in uploaded_files.values():
            if os.path.exists(file_info["file_path"]):
                os.remove(file_info["file_path"])
        
        # Clean up generated graphs
        graph_files = [
            os.path.join(temp_dir, 'list_price_vs_sold_price.png'),
            os.path.join(temp_dir, 'list_price_sqft_vs_sold_price_sqft.png')
        ]
        for graph_file in graph_files:
            if os.path.exists(graph_file):
                os.remove(graph_file)
        
        # Clear uploaded files dictionary
        uploaded_files.clear()
    except Exception as e:
        print(f"Error cleaning up temporary files: {e}")

def generate_appraisal_report(combined_df_price, input_sq_ft, is_rental):
    # Compare the average of the other properties to the target property
    # Calculate the average of the other properties
    # List containing inputs
    try:
        result = []
        # Remove commas from input_sq_ft and convert to integer
        input_sq_ft = int(input_sq_ft.replace(',', ''))
        if not is_rental:
            # Convert price columns to numeric, removing $ and commas
            for col in ['List Price', 'Sold Price']:
                combined_df_price[col] = pd.to_numeric(combined_df_price[col].str.replace('$', '').str.replace(',', ''), errors='coerce')

            for col in ['List $/Sq Ft (Living)', 'Sold $/Sq Ft (Living)']:
                # Check if the column contains string data (object dtype usually indicates strings)
                if combined_df_price[col].dtype == 'object':
                    combined_df_price[col] = pd.to_numeric(combined_df_price[col].str.replace('$', '').str.replace(',', ''), errors='coerce')
            
        
            # Exclude the first index (input property) and calculate mean of remaining comparison properties
            comparison_mean = combined_df_price['Sold $/Sq Ft (Living)'].iloc[1:].mean()
            estimated_value = input_sq_ft * comparison_mean
            result.append(f"Using the {len(combined_df_price) - 1} comparable properties, the average sold $/sq ft = ${comparison_mean:.2f}.")
            result.append(f"Applying this to {combined_df_price['Address'].iloc[0]}'s {input_sq_ft} sq ft yields an estimated value of ~ ${estimated_value:.2f}.")
            result.append(f"{combined_df_price['Address'].iloc[0]} ask of ${combined_df_price['List Price'].iloc[0]:,.0f} is {combined_df_price['List Price'].iloc[0]/estimated_value:.2f} times the estimated value.")
            return result
        else:
            for col in ['List Price']:
                combined_df_price[col] = pd.to_numeric(combined_df_price[col].str.replace('$', '').str.replace(',', ''), errors='coerce')

            for col in ['List $/Sq Ft (Living)']:
                # Check if the column contains string data (object dtype usually indicates strings)
               combined_df_price[col] = pd.to_numeric(combined_df_price[col], errors='coerce')
            # Exclude the first index (input property) and calculate mean of remaining comparison properties
            comparison_mean = combined_df_price['List $/Sq Ft (Living)'].iloc[1:].mean()
            estimated_value = input_sq_ft * comparison_mean
            result.append(f"Using the {len(combined_df_price) - 1} comparable properties, the average list $/sq ft = ${comparison_mean:.2f}.")
            result.append(f"Applying this to {combined_df_price['Address'].iloc[0]}'s {input_sq_ft} sq ft yields an estimated value of ~ ${estimated_value:.2f}.")
            result.append(f"{combined_df_price['Address'].iloc[0]} ask of ${combined_df_price['List Price'].iloc[0]:,.0f} is {combined_df_price['List Price'].iloc[0]/estimated_value:.2f} times the estimated value.")
            return result
    except Exception as e:
        print(f"Error generating appraisal report: {e}")
        return

def combine_to_dataframe(comparison_file_ids, manual_data = None, input_file: str = Query(..., description="Input file ID")):
    
    if manual_data is not None:
        try:
            # Convert manual data to the same format as extracted data
            input_property_info = [{
                'Address': manual_data.address,
                'Status': manual_data.status,
                'Subdivision': manual_data.subdivision,
                'Year Built': manual_data.yearBuilt,
                'Living Sq Ft': manual_data.livingSqFt,
                'Total Sq Ft': manual_data.totalSqFt,
                'Bedrooms': manual_data.bedrooms,
                'Bathrooms (Full)': manual_data.bathrooms,
                'Stories': manual_data.stories,
                'Garage Spaces': manual_data.garageSpaces,
                'Private Pool': manual_data.privatePool,
            }]
            
            input_price_info = [{
                'Address': manual_data.address,
                'List Price': manual_data.listPrice,
                'List $/Sq Ft (Living)': manual_data.listPricePerSqFt,
                'Sold Price': manual_data.soldPrice,
                'Sold $/Sq Ft (Living)': manual_data.soldPricePerSqFt,
                'DOM': manual_data.daysOnMarket
            }]
            
            input_features_info = [{
                'Address': manual_data.address,
                'Interior': manual_data.interior,
                'Exterior': manual_data.exterior,
                'Public Remarks': manual_data.publicRemarks
            }]
        except Exception as E:
            print("Error in combining manual data to dataframe", str(E))
            return None
    else:
        try:
                # Get file paths
            input_file_path = uploaded_files[input_file]["file_path"]
            comparison_file_paths = [uploaded_files[fid]["file_path"] for fid in comparison_file_ids]
            
            # Process input file with extract_property_info
            input_property_info, input_price_info, input_features_info, is_rental = extract_property_info(input_file_path)
        except Exception as e:
            print("Error in combining input file to dataframe", str(e))
            return None
    try:
        # Validate comparison files exist
        for file_id in comparison_file_ids:
            if file_id not in uploaded_files or uploaded_files[file_id]["type"] != "comparison":
                raise HTTPException(status_code=404, detail=f"Comparison file {file_id} not found")
        
        # Get comparison file paths
        comparison_file_paths = [uploaded_files[fid]["file_path"] for fid in comparison_file_ids]
        # Result lists
        all_comparison_property_info = []
        all_comparison_price_info = []
        all_comparison_features_info = []
        # Process all comparison files
        for comp_file_path in comparison_file_paths:
            comp_property_info, comp_price_info, comp_features_info, is_rental = extract_property_info(comp_file_path)
            if comp_property_info and comp_price_info:
                all_comparison_property_info.extend(comp_property_info)
                all_comparison_price_info.extend(comp_price_info)
                all_comparison_features_info.extend(comp_features_info)
        # Combine all data
        all_property_info = input_property_info + all_comparison_property_info if input_property_info and all_comparison_property_info else (input_property_info or all_comparison_property_info or [])
        all_price_info = input_price_info + all_comparison_price_info if input_price_info and all_comparison_price_info else (input_price_info or all_comparison_price_info or [])
        all_features_info = input_features_info + all_comparison_features_info if input_features_info and all_comparison_features_info else (input_features_info or all_comparison_features_info or [])
        # Convert to DataFrames
        all_property_info = pd.DataFrame(all_property_info)
        all_price_info = pd.DataFrame(all_price_info)
        all_features_info = pd.DataFrame(all_features_info)
        return all_property_info, all_price_info, all_features_info, is_rental
    except Exception as e:
        print("Error in combining all data into dataframe", str(e))
        return None

# Create FastAPI app instance
app = FastAPI()

app.add_middleware(
CORSMiddleware,
allow_origins=["*"],
allow_credentials=True,
allow_methods=["*"],
allow_headers=["*"],
)
input_file_path = ""
# Global storage for uploaded files (in production, use a database)
uploaded_files = {}
# Create temporary directory for processing
temp_dir = tempfile.mkdtemp(prefix="real_estate_")

# Create reports directory for final outputs only
reports_dir = "reports"
os.makedirs(reports_dir, exist_ok=True)

# Pydantic model for manual input data
class ManualInputData(BaseModel):
    address: str
    status: str
    subdivision: str
    yearBuilt: str
    livingSqFt: str
    totalSqFt: str
    bedrooms: str
    bathrooms: str
    stories: str
    garageSpaces: str
    privatePool: str
    listPrice: str
    listPricePerSqFt: str
    soldPrice: str
    soldPricePerSqFt: str
    daysOnMarket: str
    isRental: bool
    interior: str
    exterior: str
    publicRemarks: str

# API Endpoints
@app.post("/upload-input-pdf")
async def upload_input_pdf(file: UploadFile = File(...)):
    """Upload the main MLS report PDF"""
    try:

        # Validate file type
        if not file.filename.lower().endswith('.pdf'):
            raise HTTPException(status_code=400, detail="Only PDF files are allowed")
        
        # Generate unique file ID
        file_id = f"input_{uuid.uuid4().hex[:8]}"
        
        # Save file to temporary directory
        file_path = os.path.join(temp_dir, f"{file_id}.pdf")
        global input_file_path
        input_file_path = file_path
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        # Store file info
        uploaded_files[file_id] = {
            "filename": file.filename,
            "file_path": file_path,
            "file_size": os.path.getsize(file_path),
            "type": "input"
        }
        
        return {
            "success": True,
            "message": "Input PDF uploaded successfully",
            "file_id": file_id,
            "filename": file.filename,
            "file_size": uploaded_files[file_id]["file_size"]
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")

@app.post("/upload-comparison-pdf")
async def upload_comparison_pdf(files: List[UploadFile] = File(...)):
    """Upload comparison property PDFs"""
    try:
        uploaded_file_info = []
        for file in files:
            # Validate file type
            if not file.filename.lower().endswith('.pdf'):
                raise HTTPException(status_code=400, detail=f"File {file.filename} is not a PDF")
            
            # Generate unique file ID
            file_id = f"comp_{uuid.uuid4().hex[:8]}"
            
            # Save file to temporary directory
            file_path = os.path.join(temp_dir, f"{file_id}.pdf")
            with open(file_path, "wb") as buffer:
                shutil.copyfileobj(file.file, buffer)
            temp_property_type = extract_property_type(file_path)
            
            # Store file info
            uploaded_files[file_id] = {
                "filename": file.filename,
                "file_path": file_path,
                "file_size": os.path.getsize(file_path),
                "type": "comparison"
            }
            
            uploaded_file_info.append({
                "file_id": file_id,
                "filename": file.filename,
                "file_size": uploaded_files[file_id]["file_size"]
            })
            global input_file_path
            current_property_type = extract_property_type(input_file_path)
            if temp_property_type != current_property_type:
                try:
                    print("Type mismatch")
                    # Call comparison function to auto fill the data
                    # Think of best way to optimize this as the information is already extracted from the file, save locally it does not have to be run again
                    property_info, price_info, features_info, is_rental = extract_property_info(input_file_path)
                    
                    extracted_data = {}
                    
                    if property_info and len(property_info) > 0:
                        for key, value in property_info[0].items():
                            key = key.replace(" ", "")
                            key  = key.lower()
                            if value is not None:
                                extracted_data[key] = value
                    if features_info and len(features_info) > 0:
                        for key, value in features_info[0].items():
                            key = key.replace(" ", "")
                            key  = key.lower()
                            if value is not None:
                                extracted_data[key] = value
                    return {
                        "success": True,
                        "type_mismatch": True,
                        "message": "Type mismatch, auto filled data",
                        "uploaded_files": uploaded_file_info,
                        "extracted_data": extracted_data   
                    }
                except Exception as e:
                    print(f"Error in type mismatch: {e}")
            
        return {
            "success": True,
            "type_mismatch": False,
            "message": f"{len(uploaded_file_info)} comparison PDF(s) uploaded successfully",
            "uploaded_files": uploaded_file_info
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")
@app.get("/generate-report-chatgpt")
async def generate_report_chatgpt(input_file: str = Query(..., description="Input file ID"), 
                            comparison_files: str = Query(..., description="Comma-separated comparison file IDs")):
    """Generate property comparison report"""
    try:
        # Validate input file exists
        if input_file not in uploaded_files or uploaded_files[input_file]["type"] != "input":
            raise HTTPException(status_code=404, detail="Input file not found")
        
        # Parse comparison file IDs
        comparison_file_ids = [fid.strip() for fid in comparison_files.split(",")]
        
        # Combine all data into dataframe
        all_property_info, all_price_info, all_features_info, is_rental = combine_to_dataframe(comparison_file_ids, None, input_file)

        # Generate prompt
        prompt = generate_chatgpt_prompt(all_property_info, all_price_info, all_features_info)

        return {
        "prompt": prompt,
        "message": "Prompt generated successfully",
        "success": True
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Report generation failed: {str(e)}")


@app.get("/generate-report")
async def generate_report(input_file: str = Query(..., description="Input file ID"), 
                            comparison_files: str = Query(..., description="Comma-separated comparison file IDs")):
    """Generate property comparison report"""
    try:
        # Validate input file exists
        if input_file not in uploaded_files or uploaded_files[input_file]["type"] != "input":
            raise HTTPException(status_code=404, detail="Input file not found")
        
        # Parse comparison file IDs
        comparison_file_ids = [fid.strip() for fid in comparison_files.split(",")]
        
        all_property_info, all_price_info, all_features_info, is_rental = combine_to_dataframe(comparison_file_ids, None, input_file)

        combined_df = all_property_info
        combined_df_price = all_price_info
        combined_df_features = all_features_info

        temp_pdf_path = os.path.join(temp_dir, "property_comparison.pdf")
        appraisal_report = write_designed_cma(
            temp_pdf_path,
            combined_df,
            combined_df_price,
            combined_df_features,
            is_rental,
        )
        
        # Generate unique report ID
        report_id = f"report_{uuid.uuid4().hex[:8]}"
        
        # Move generated PDF to reports directory (final output)
        report_path = os.path.join(reports_dir, f"{report_id}.pdf")
        shutil.move(temp_pdf_path, report_path)
        
        # Clean up temporary files
        cleanup_temp_files()
        
        # Convert DataFrames to dictionaries for JSON response
        property_comparison = {}
        for col in combined_df.columns:
            # Convert column to dict and replace NaN values with 'N/A'
            col_dict = combined_df[col].to_dict()
            for key, value in col_dict.items():
                if pd.isna(value):
                    col_dict[key] = 'N/A'
            property_comparison[col] = col_dict
        
        price_analysis = {}
        for col in combined_df_price.columns:
            # Convert column to dict and replace NaN values with 'N/A'
            col_dict = combined_df_price[col].to_dict()
            # Replace NaN values with 'N/A'
            for key, value in col_dict.items():
                if pd.isna(value):
                    col_dict[key] = 'N/A'
            price_analysis[col] = col_dict
        
        return {
            "success": True,
            "message": "Report generated successfully",
            "report_data": {
                "property_comparison": property_comparison,
                "price_analysis": price_analysis,
                "appraisal_report": appraisal_report
            },
            "report_id": report_id,
            "report_url": f"/download-report/{report_id}",
            "graphs_generated": [
                "list_price_vs_sold_price.png",
                "list_price_sqft_vs_sold_price_sqft.png"
            ]
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Report generation failed: {str(e)}")

@app.post("/generate-chatgpt-prompt-manual")
async def generate_chatgpt_prompt_manual(manual_data: ManualInputData, comparison_files: str = Query(..., description="Comma-separated comparison file IDs")):
    try:
        # Parse comparison file IDs
        comparison_file_ids = [fid.strip() for fid in comparison_files.split(",")]
        
        all_property_info, all_price_info, all_features_info, is_rental = combine_to_dataframe(comparison_file_ids, manual_data, None)
        prompt = generate_chatgpt_prompt(all_property_info, all_price_info, all_features_info)
        return {
            "success": True,
            "message": "Prompt generated successfully",
            "prompt": prompt
        }

    except Exception as e:
        print("Error in generating manual chatgpt prompt", str(e))

# HANDLE MANUAL INPUT
@app.post("/generate-report-manual")
async def generate_report_manual(manual_data: ManualInputData, comparison_files: str = Query(..., description="Comma-separated comparison file IDs")):
    """Generate property comparison report with manual input data"""
    try:
        # Parse comparison file IDs
        comparison_file_ids = [fid.strip() for fid in comparison_files.split(",")]
        
        all_property_info, all_price_info, all_features_info, is_rental = combine_to_dataframe(comparison_file_ids, manual_data=manual_data, input_file=None)

        combined_df = all_property_info
        combined_df_price = all_price_info
        combined_df_features = all_features_info

        temp_pdf_path = os.path.join(temp_dir, "property_comparison.pdf")
        appraisal_report = write_designed_cma(
            temp_pdf_path,
            combined_df,
            combined_df_price,
            combined_df_features,
            is_rental,
        )
        
        # Generate unique report ID
        report_id = f"report_{uuid.uuid4().hex[:8]}"
        
        # Move generated PDF to reports directory (final output)
        report_path = os.path.join(reports_dir, f"{report_id}.pdf")
        shutil.move(temp_pdf_path, report_path)
        
        # Clean up temporary files
        cleanup_temp_files()
        
        property_comparison = {}
        for col in combined_df.columns:
            # Convert column to dict and replace NaN values with 'N/A'
            col_dict = combined_df[col].to_dict()
            for key, value in col_dict.items():
                if pd.isna(value):
                    col_dict[key] = 'N/A'
            property_comparison[col] = col_dict
        
        price_analysis = {}
        for col in combined_df_price.columns:
            # Convert column to dict and replace NaN values with 'N/A'
            col_dict = combined_df_price[col].to_dict()
            # Replace NaN values with 'N/A'
            for key, value in col_dict.items():
                if pd.isna(value):
                    col_dict[key] = 'N/A'
            price_analysis[col] = col_dict
        return {
            "success": True,
            "message": "Report generated successfully",
            "report_data": {
                "property_comparison": property_comparison,
                "price_analysis": price_analysis,
                "appraisal_report": appraisal_report
            },
            "report_id": report_id,
            "report_url": f"/download-report/{report_id}",
            "graphs_generated": [
                "list_price_vs_sold_price.png",
                "list_price_sqft_vs_sold_price_sqft.png"
            ]
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Report generation failed: {str(e)}")

@app.get("/download-report/{report_id}")
async def download_report(report_id: str):
    """Download the generated PDF report"""
    try:
        report_path = os.path.join("reports", f"{report_id}.pdf")
        
        if not os.path.exists(report_path):
            raise HTTPException(status_code=404, detail="Report not found")
        
        return FileResponse(
            path=report_path,
            filename=f"property_comparison_{report_id}.pdf",
            media_type="application/pdf"
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Download failed: {str(e)}")

@app.get("/view-report/{report_id}")
async def view_report(report_id: str):
    """View the generated PDF report in browser"""
    try:
        report_path = os.path.join("reports", f"{report_id}.pdf")
        if not os.path.exists(report_path):
            raise HTTPException(status_code=404, detail="Report not found")
        
        return FileResponse(
            path=report_path,
            media_type="application/pdf",
            headers={"Content-Disposition": "inline"}
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"View failed: {str(e)}")

@app.get("/files")
async def list_uploaded_files():
    """List all uploaded files (for debugging)"""
    return {
        "uploaded_files": uploaded_files
    }

@app.delete("/files/{file_id}")
async def delete_file(file_id: str):
    """Delete an uploaded file"""
    try:
        if file_id not in uploaded_files:
            raise HTTPException(status_code=404, detail="File not found")
        
        file_info = uploaded_files[file_id]
        if os.path.exists(file_info["file_path"]):
            os.remove(file_info["file_path"])
        del uploaded_files[file_id]
        
        return {
            "success": True,
            "message": f"File {file_id} deleted successfully"
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Delete failed: {str(e)}")

frontend_dist = Path(__file__).resolve().parent.parent / "real_estate_app" / "dist"
if frontend_dist.is_dir():
    app.mount(
        "/",
        StaticFiles(directory=str(frontend_dist), html=True),
        name="frontend",
    )

def cleanup_on_shutdown():
    """Clean up temporary directory on server shutdown"""
    try:
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir)
    except Exception as e:
        print(f"Error cleaning up temporary directory: {e}")

# %%
if __name__ == "__main__":
    try:
        uvicorn.run(app, host="0.0.0.0", port=8000)
    finally:
        cleanup_on_shutdown()
