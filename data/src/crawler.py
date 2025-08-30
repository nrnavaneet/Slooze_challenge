"""
IndiaMART Web Scraper

A Python web scraper for extracting supplier and product data from IndiaMART directory.
Collects company information, product details, and business credentials with rate limiting.

Requirements:
- selenium
- pandas
- chrome/chromium browser
- chromedriver

Usage:
    python scraper.py
"""

import json
import os
import re
import time

import pandas as pd
from rich.console import Console
from rich.panel import Panel
from rich.progress import track
from rich.table import Table
from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

WAIT_TIME = 10

# Configuration variables (set in main or by tests)
category_name = None
NUM_PAGES = None
CATEGORY_URL = None


def init_driver():
    """
    Initialize Chrome WebDriver with optimized settings.

    Returns:
        webdriver.Chrome: Configured Chrome driver instance
    """
    options = webdriver.ChromeOptions()
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--headless")
    driver = webdriver.Chrome(options=options)
    driver.maximize_window()
    return driver


def safe_get_text(element, selector, default=None):
    """
    Safely extract text from element using CSS selector.

    Args:
        element: Selenium WebElement to search within
        selector (str): CSS selector string
        default: Default value if element not found

    Returns:
        str: Extracted text or default value
    """
    try:
        found_element = element.find_element(By.CSS_SELECTOR, selector)
        return found_element.text.strip() if found_element.text.strip() else default
    except Exception:
        return default


def safe_get_attribute(element, selector, attribute, default=None):
    """
    Safely extract attribute value from element.

    Args:
        element: Selenium WebElement to search within
        selector (str): CSS selector string
        attribute (str): Attribute name to extract
        default: Default value if element/attribute not found

    Returns:
        str: Attribute value or default value
    """
    try:
        return element.find_element(By.CSS_SELECTOR, selector).get_attribute(attribute)
    except Exception:
        return default


def extract_company_credentials(supplier):
    """
    Extract business verification and credibility data from supplier element.

    Args:
        supplier: Selenium WebElement representing supplier listing

    Returns:
        tuple: (gst_verified, trustseal_verified, years_in_business, response_rate)
            - gst_verified (bool): GST verification status
            - trustseal_verified (bool): TrustSeal verification status
            - years_in_business (int): Years of operation
            - response_rate (int): Response rate percentage
    """
    gst_verified = bool(supplier.find_elements(By.CSS_SELECTOR, ".gstv_icn, .gst-ver"))
    trustseal_verified = bool(
        supplier.find_elements(By.CSS_SELECTOR, ".tsclick, .ts_icn"),
    )

    years_in_business = None
    for elem in supplier.find_elements(By.TAG_NAME, "span"):
        if "yrs" in elem.text or "years" in elem.text:
            match = re.search(r"(\d+)\s*yrs?", elem.text)
            if match:
                years_in_business = int(match.group(1))
                break

    response_rate = None
    rr_text = safe_get_text(supplier, ".pns-rr")
    if rr_text:
        match = re.search(r"(\d+)%", rr_text)
        if match:
            response_rate = int(match.group(1))

    return gst_verified, trustseal_verified, years_in_business, response_rate


def scrape_page(driver, url):
    """
    Scrape supplier and product data from a single IndiaMART page.

    Args:
        driver: Selenium WebDriver instance
        url (str): Page URL to scrape

    Returns:
        list: List of dictionaries containing scraped data with keys:
            Company, Address, GST Verified, TrustSeal Verified,
            Years in Business, Response Rate, Product Name, Price,
            Product Link, Product Image
    """
    print(f"Loading page: {url}")
    driver.get(url)
    time.sleep(5)

    try:
        suppliers = WebDriverWait(driver, WAIT_TIME).until(
            EC.presence_of_all_elements_located(
                (By.CSS_SELECTOR, "li.mList, li.lst.lst_cl"),
            ),
        )
        print(f"Found {len(suppliers)} supplier listings")
    except TimeoutException:
        print(f"Timeout loading page: {url}")
        return []

    rows = []

    for idx, supplier in enumerate(suppliers):
        try:
            company = (
                safe_get_text(supplier, "h2.lcname a span")
                or safe_get_text(supplier, "a.mCnme span")
                or safe_get_text(supplier, "h2.lcname")
                or f"Company_{idx+1}"
            )

            address = (
                safe_get_text(supplier, "p.sm.clg span")
                or safe_get_text(supplier, ".clg")
                or safe_get_text(supplier, "[data-rlocation]")
                or "Address not available"
            )

            gst_verified, trustseal_verified, years_in_business, response_rate = (
                extract_company_credentials(supplier)
            )

            products = supplier.find_elements(
                By.CSS_SELECTOR,
                "div.cln-3.inner.smprd, ul.slrPrdUl li, .slrPrd",
            )

            if not products:
                rows.append(
                    {
                        "Company": company,
                        "Address": address,
                        "GST Verified": gst_verified,
                        "TrustSeal Verified": trustseal_verified,
                        "Years in Business": years_in_business,
                        "Response Rate": response_rate,
                        "Product Name": None,
                        "Price": None,
                        "Product Link": None,
                        "Product Image": None,
                    },
                )
            else:
                for product in products:
                    product_name = (
                        safe_get_text(product, "a.smTle.elps")
                        or safe_get_text(product, ".prodNameClamp h3")
                        or safe_get_text(product, "h3")
                        or safe_get_text(product, "a")
                    )
                    product_link = safe_get_attribute(
                        product,
                        "a.smTle.elps, a",
                        "href",
                    )
                    price = (
                        safe_get_text(product, "span.gtqte")
                        or safe_get_text(product, ".prc.cp.tcur")
                        or safe_get_text(product, ".mPrc")
                    )
                    product_image = safe_get_attribute(product, "img", "src")

                    rows.append(
                        {
                            "Company": company,
                            "Address": address,
                            "GST Verified": gst_verified,
                            "TrustSeal Verified": trustseal_verified,
                            "Years in Business": years_in_business,
                            "Response Rate": response_rate,
                            "Product Name": product_name,
                            "Price": price,
                            "Product Link": product_link,
                            "Product Image": product_image,
                        },
                    )

        except Exception as e:
            print(f"Error processing supplier {idx+1}: {e}")
            continue

    return rows


console = Console()


def main():
    """
    Main scraper function with clean Rich output.
    Shows page scraping progress and final summary.
    """
    global category_name, NUM_PAGES, CATEGORY_URL
    if category_name is None:
        category_name = input(
            "Enter category name (e.g., Basmati Rice, Laptops, Vegetables): ",
        ).strip()
    if NUM_PAGES is None:
        NUM_PAGES = int(input("Enter number of pages to scrape: ").strip())
    CATEGORY_URL = f"https://dir.indiamart.com/impcat/{category_name}.html"

    driver = init_driver()
    all_data = []

    try:
        for page in track(range(1, NUM_PAGES + 1), description="Scraping pages..."):
            page_url = f"{CATEGORY_URL}?page={page}"
            page_data = scrape_page(driver, page_url)
            all_data.extend(page_data)
            time.sleep(1)
    finally:
        driver.quit()

    if all_data:
        df = pd.DataFrame(all_data)
        os.makedirs("data/raw", exist_ok=True)
        filename = f"data/raw/indiamart_{category_name.replace(' ', '_')}_cleaned.csv"
        df.to_csv(filename, index=False)

        summary_stats = {
            "Total Products": int(len(df)),
            "Unique Companies": int(df["Company"].nunique()),
            "GST Verified Companies": int(df["GST Verified"].sum()),
            "TrustSeal Verified Companies": int(df["TrustSeal Verified"].sum()),
            "Products with Prices": int(df["Price"].notna().sum()),
        }

        table = Table(title="Scraping Summary")
        table.add_column("Metric", justify="left", style="cyan", no_wrap=True)
        table.add_column("Value", justify="right", style="magenta")

        for key, value in summary_stats.items():
            table.add_row(key, str(value))

        console.print(
            Panel.fit(
                table,
                title="[bold yellow]IndiaMART Scraping Results[/bold yellow]",
            ),
        )

        summary_filename = (
            f"data/raw/scraping_summary_{category_name.replace(' ', '_')}.json"
        )
        with open(summary_filename, "w") as f:
            json.dump(summary_stats, f, indent=2)
        print(f"Summary saved to: {summary_filename}")
        print(f"\nData saved to: {filename}")
    else:
        console.print("[red]No products found.[/red]")


if __name__ == "__main__":
    main()
