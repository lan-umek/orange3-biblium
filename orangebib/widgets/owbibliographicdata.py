# -*- coding: utf-8 -*-
"""
Load Bibliographic Data Widget - Orange widget for bibliometric data.
"""

import os
import re
import logging
from pathlib import Path
from typing import Optional, Dict, List

import numpy as np
import pandas as pd
from urllib.parse import urlparse

from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QLineEdit, QComboBox, QPushButton, QSpinBox,
    QGroupBox, QRadioButton, QButtonGroup, QFileDialog,
    QProgressBar, QTabWidget, QCheckBox, QPlainTextEdit,
    QScrollArea, QFrame, QApplication,
)
from AnyQt.QtCore import Qt, QThread, pyqtSignal

from Orange.data import Table, Domain, ContinuousVariable, DiscreteVariable, StringVariable
from Orange.widgets import settings
from Orange.widgets.widget import OWWidget, Output, Msg
from Orange.widgets.utils.widgetpreview import WidgetPreview

from orangebib import sources as bibsources

# Try to import biblium
HAS_BIBLIUM = False
BIBLIUM_DIR = None
BIBLIUM_DATA_DIR = None
BIBLIUM_ADDITIONAL_DIR = None
COUNTRY_CODE_TO_NAME = {}

try:
    import biblium
    from biblium.biblium_main import BiblioAnalysis
    BIBLIUM_DIR = os.path.dirname(biblium.__file__)
    BIBLIUM_DATA_DIR = os.path.join(BIBLIUM_DIR, "data")
    BIBLIUM_ADDITIONAL_DIR = os.path.join(BIBLIUM_DIR, "additional files")
    if os.path.exists(BIBLIUM_DATA_DIR):
        HAS_BIBLIUM = True
    
    # Load country code to name mapping from Biblium
    countries_file = os.path.join(BIBLIUM_ADDITIONAL_DIR, "countries.xlsx")
    if os.path.exists(countries_file):
        try:
            df_countries = pd.read_excel(countries_file)
            COUNTRY_CODE_TO_NAME = df_countries.set_index("Code").to_dict()["Name"]
        except Exception:
            pass
except Exception:
    pass

# Fallback country codes if Biblium not available
if not COUNTRY_CODE_TO_NAME:
    COUNTRY_CODE_TO_NAME = {
        "US": "United States", "GB": "United Kingdom", "DE": "Germany",
        "FR": "France", "IT": "Italy", "ES": "Spain", "NL": "Netherlands",
        "BE": "Belgium", "AT": "Austria", "CH": "Switzerland", "SE": "Sweden",
        "NO": "Norway", "DK": "Denmark", "FI": "Finland", "PL": "Poland",
        "CZ": "Czech Republic", "HU": "Hungary", "PT": "Portugal", "GR": "Greece",
        "IE": "Ireland", "RO": "Romania", "BG": "Bulgaria", "HR": "Croatia",
        "SI": "Slovenia", "SK": "Slovakia", "LT": "Lithuania", "LV": "Latvia",
        "EE": "Estonia", "CY": "Cyprus", "LU": "Luxembourg", "MT": "Malta",
        "CN": "China", "JP": "Japan", "KR": "South Korea", "IN": "India",
        "AU": "Australia", "NZ": "New Zealand", "CA": "Canada", "MX": "Mexico",
        "BR": "Brazil", "AR": "Argentina", "CL": "Chile", "CO": "Colombia",
        "RU": "Russia", "UA": "Ukraine", "TR": "Turkey", "IL": "Israel",
        "SA": "Saudi Arabia", "AE": "United Arab Emirates", "EG": "Egypt",
        "ZA": "South Africa", "NG": "Nigeria", "KE": "Kenya", "MA": "Morocco",
        "TW": "Taiwan", "HK": "Hong Kong", "SG": "Singapore", "MY": "Malaysia",
        "TH": "Thailand", "ID": "Indonesia", "PH": "Philippines", "VN": "Vietnam",
        "PK": "Pakistan", "BD": "Bangladesh", "IR": "Iran", "IQ": "Iraq",
    }

try:
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False

# COBISS / SICRIS personal-bibliography loader (optional)
HAS_COBISS = False
COBISS_IMPORT_ERROR = ""
try:
    from biblium.cobiss_api import fetch_personal_bibliography_to_csv
    HAS_COBISS = True
except Exception as _cobiss_exc:  # noqa: BLE001 - capture any import-chain error
    fetch_personal_bibliography_to_csv = None
    COBISS_IMPORT_ERROR = f"{type(_cobiss_exc).__name__}: {_cobiss_exc}"

logger = logging.getLogger(__name__)


DATABASE_OPTIONS = {
    "Auto-detect": "",
    "OpenAlex": "oa",
    "Scopus": "scopus",
    "Web of Science": "wos",
    "PubMed": "pubmed",
    "Dimensions": "dimensions",
    "Lens.org": "lens",
    "Generic CSV": "generic",
}

PREPROCESS_LEVELS = {
    0: "0 - None (raw data)",
    1: "1 - Basic (countries, labels)",
    2: "2 - Standard (keywords, text)",
    3: "3 - Extended (science mappings)",
    4: "4 - Full (interdisciplinarity)",
}

SAMPLE_DATASETS = {
    "none": {"name": "None", "filename": None, "db": "", "records": ""},
    "scopus": {"name": "Scopus Sample", "filename": "scopus dataset.csv", "db": "scopus", "records": "~200"},
    "wos": {"name": "WoS Sample", "filename": "wos dataset.txt", "db": "wos", "records": "~500"},
    "openalex": {"name": "OpenAlex Sample", "filename": "open alex dataset.csv", "db": "oa", "records": "~600"},
    # A dataset chosen from the catalogue of biblium.datasets (see the two
    # combo boxes below the radio buttons).
    "catalogue": {"name": "Domain dataset", "filename": None, "db": "oa", "records": "~200, OpenAlex"},
}

SEARCH_BY_OPTIONS = ["Keywords", "Author", "Institution", "ISSN/Journal", "DOI List"]
DOC_TYPE_OPTIONS = ["All", "article", "review", "book-chapter", "book", "proceedings-article", "preprint", "dissertation"]


class FetchWorker(QThread):
    """Background worker for API fetching with progress signals."""
    progress = pyqtSignal(int, str)
    finished = pyqtSignal(object, str)  # result, error
    
    def __init__(self, params: dict):
        super().__init__()
        self.params = params
        self._cancelled = False
    
    def cancel(self):
        self._cancelled = True
    
    def run(self):
        try:
            import requests
            
            query = self.params["query"]
            search_type = self.params["search_type"]
            year_from = self.params["year_from"]
            year_to = self.params["year_to"]
            doc_type = self.params.get("doc_type")
            max_results = self.params["max_results"]
            open_access = self.params.get("open_access", False)
            email = self.params.get("email", "")
            api_key = bibsources.openalex_key(self.params.get("api_key"))
            headers = bibsources.openalex_headers(api_key)
            
            self.progress.emit(5, "Building query...")
            
            # Build filters
            filter_parts = [f"publication_year:{year_from}-{year_to}"]
            
            if doc_type:
                filter_parts.append(f"type:{doc_type}")
            if open_access:
                filter_parts.append("is_oa:true")
            
            # Handle search types - two-step process for author/institution
            search_param = None
            if search_type == "Keywords":
                search_param = query
            elif search_type == "Author":
                if "0000-" in query:
                    # ORCID - use directly
                    orcid = query.strip()
                    if not orcid.startswith("https://"):
                        orcid = f"https://orcid.org/{orcid}"
                    filter_parts.append(f"author.orcid:{orcid}")
                else:
                    # Two-step: search authors first, then filter works by author ID
                    self.progress.emit(7, "Finding author...")
                    try:
                        author_resp = requests.get(
                            "https://api.openalex.org/authors",
                            params={"search": query, "per_page": 5},
                            headers=headers, timeout=15
                        )
                        auth_error = bibsources.openalex_auth_error(
                            author_resp.status_code, bool(api_key))
                        if auth_error:
                            self.finished.emit(None, auth_error)
                            return
                        if author_resp.status_code == 200:
                            author_data = author_resp.json()
                            authors = author_data.get("results", [])
                            if authors:
                                author_ids = [a.get("id") for a in authors[:3] if a.get("id")]
                                if author_ids:
                                    filter_parts.append(f"authorships.author.id:{('|').join(author_ids)}")
                                else:
                                    self.finished.emit(None, f"No authors found matching '{query}'")
                                    return
                            else:
                                self.finished.emit(None, f"No authors found matching '{query}'")
                                return
                        else:
                            self.finished.emit(None, f"Author search failed: {author_resp.status_code}")
                            return
                    except Exception as e:
                        self.finished.emit(None, f"Author search error: {e}")
                        return
            elif search_type == "Institution":
                # Two-step: search institutions first
                self.progress.emit(7, "Finding institution...")
                try:
                    inst_resp = requests.get(
                        "https://api.openalex.org/institutions",
                        params={"search": query, "per_page": 3},
                        headers=headers, timeout=15
                    )
                    auth_error = bibsources.openalex_auth_error(
                        inst_resp.status_code, bool(api_key))
                    if auth_error:
                        self.finished.emit(None, auth_error)
                        return
                    if inst_resp.status_code == 200:
                        inst_data = inst_resp.json()
                        institutions = inst_data.get("results", [])
                        if institutions:
                            inst_ids = [i.get("id") for i in institutions[:2] if i.get("id")]
                            if inst_ids:
                                filter_parts.append(f"institutions.id:{('|').join(inst_ids)}")
                            else:
                                self.finished.emit(None, f"No institutions found matching '{query}'")
                                return
                        else:
                            self.finished.emit(None, f"No institutions found matching '{query}'")
                            return
                    else:
                        self.finished.emit(None, f"Institution search failed: {inst_resp.status_code}")
                        return
                except Exception as e:
                    self.finished.emit(None, f"Institution search error: {e}")
                    return
            elif search_type == "ISSN/Journal":
                if query.replace("-", "").isdigit():
                    filter_parts.append(f"primary_location.source.issn:{query}")
                else:
                    filter_parts.append(f"primary_location.source.display_name.search:{query}")
            elif search_type == "DOI List":
                dois = [d.strip() for d in query.split(",") if d.strip()]
                if dois:
                    filter_parts.append(f"doi:{('|').join(dois)}")
            
            base_url = "https://api.openalex.org/works"
            per_page = min(200, max_results)
            
            # Result ordering: decides which records are returned when fewer
            # than all matching records are fetched (see orangebib.sources).
            sort_value = bibsources.sort_value(
                self.params.get("sort"), self.params.get("sort_secondary"),
                has_search=bool(search_param))
            
            params = {
                "filter": ",".join(filter_parts),
            }
            if search_param:
                params["search"] = search_param
            if email:
                params["mailto"] = email
            
            self.progress.emit(10, "Connecting to OpenAlex...")
            
            records = []
            page = 0
            cursor = "*"
            max_pages = (max_results // per_page) + 2
            
            while len(records) < max_results and page < max_pages:
                if self._cancelled:
                    self.finished.emit(None, "Cancelled")
                    return
                
                page += 1
                pct = min(85, 10 + int(75 * len(records) / max_results))
                self.progress.emit(pct, f"Page {page}: {len(records)} records...")
                
                # Cursor paging for sorted queries, sample + page for random.
                for stale in ("sort", "cursor", "sample", "seed", "page", "per_page"):
                    params.pop(stale, None)
                params.update(bibsources.page_params(
                    sort_value, max_results, len(records), cursor, page, per_page))
                
                try:
                    resp = requests.get(base_url, params=params,
                                        headers=headers, timeout=30)
                    auth_error = bibsources.openalex_auth_error(
                        resp.status_code, bool(api_key))
                    if auth_error:
                        if records:
                            auth_error += (f" {len(records)} records were "
                                           "received before the request was refused.")
                        self.finished.emit(None, auth_error)
                        return
                    resp.raise_for_status()
                    data = resp.json()
                except requests.exceptions.Timeout:
                    self.finished.emit(None, "Request timed out (30s). Try reducing max results.")
                    return
                except requests.exceptions.ConnectionError as e:
                    self.finished.emit(None, f"Connection error: {e}")
                    return
                except requests.exceptions.RequestException as e:
                    self.finished.emit(None, f"Request error: {e}")
                    return
                
                results = data.get("results", [])
                if not results:
                    break
                
                for work in results:
                    rec = self._parse_work(work)
                    records.append(rec)
                    if len(records) >= max_results:
                        break
                
                cursor = data.get("meta", {}).get("next_cursor")
                if sort_value == "random":
                    if len(results) < per_page:
                        break  # last page of the sample
                elif not cursor:
                    break
            
            self.progress.emit(90, f"Creating DataFrame ({len(records)} records)...")
            
            df = pd.DataFrame(records) if records else pd.DataFrame()
            
            self.progress.emit(100, "Complete")
            self.finished.emit(df, "")
            
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.finished.emit(None, f"{type(e).__name__}: {e}")
    
    def _parse_work(self, work):
        """Parse OpenAlex work to dict with Bibliometric Counts-compatible column names."""
        authors = []
        author_ids = []
        institutions = []
        country_codes = set()
        
        for auth in work.get("authorships", []):
            ai = auth.get("author", {})
            if ai.get("display_name"):
                authors.append(ai["display_name"])
            if ai.get("id"):
                author_ids.append(ai["id"])
            for inst in auth.get("institutions", []):
                if inst.get("display_name"):
                    institutions.append(inst["display_name"])
                if inst.get("country_code"):
                    country_codes.add(inst["country_code"])
            for c in auth.get("countries", []):
                country_codes.add(c)
        
        # Convert country codes to names
        country_names = []
        for code in country_codes:
            if code:
                name = COUNTRY_CODE_TO_NAME.get(code, code)
                country_names.append(name)
        
        source_name = None
        source_issn = None
        loc = work.get("primary_location", {})
        if loc and loc.get("source"):
            src = loc["source"]
            source_name = src.get("display_name")
            source_issn = src.get("issn_l")
        
        # Extract keywords from multiple OpenAlex fields
        concepts = [c.get("display_name", "") for c in work.get("concepts", [])[:10] if c.get("display_name")]
        topics = [t.get("display_name", "") for t in work.get("topics", [])[:5] if t.get("display_name")]
        keywords_raw = [k.get("display_name", "") or k.get("keyword", "") for k in work.get("keywords", [])]
        keywords_raw = [k for k in keywords_raw if k]
        sdgs = [s.get("display_name", "") for s in work.get("sustainable_development_goals", []) if s.get("display_name")]
        
        # Combine all keyword-like fields
        all_keywords = list(set(keywords_raw + concepts + topics))
        
        oa = work.get("open_access", {})
        refs = work.get("referenced_works", [])
        
        # Reconstruct abstract from inverted index
        abstract = ""
        abs_inv = work.get("abstract_inverted_index")
        if abs_inv:
            try:
                positions = []
                for word, pos_list in abs_inv.items():
                    for pos in pos_list:
                        positions.append((pos, word))
                positions.sort(key=lambda x: x[0])
                abstract = " ".join(word for _, word in positions)
            except:
                pass
        
        # Return dict with column names matching Bibliometric Counts expectations
        return {
            # Identifiers
            "openalex_id": work.get("id", ""),
            "DOI": work.get("doi"),
            
            # Core fields with standard names
            "Title": work.get("title") or work.get("display_name"),
            "Year": work.get("publication_year"),
            "Publication Year": work.get("publication_year"),
            "publication_date": work.get("publication_date"),
            
            # Document type
            "Document Type": work.get("type"),
            "type": work.get("type"),
            
            # Citation metrics
            "Cited by": work.get("cited_by_count", 0),
            "cited_by_count": work.get("cited_by_count", 0),
            
            # Open access
            "is_oa": oa.get("is_oa", False),
            "oa_status": oa.get("oa_status"),
            
            # Authors
            "Authors": "|".join(authors),
            "author_ids": "|".join(author_ids),
            "Authors Count": len(authors),
            
            # Affiliations/Institutions
            "Affiliations": "|".join(list(set(institutions))),
            
            # Countries - converted from codes to full names
            "Countries": "|".join(country_names),
            
            # Keywords - multiple columns for compatibility
            "Author Keywords": "|".join(all_keywords),
            "Keywords": "|".join(all_keywords),
            "Index Keywords": "|".join(concepts),
            
            # Topics/Subject Areas - both names for compatibility
            "Topics": "|".join(topics),
            "Subject Area": "|".join(topics),
            "SDGs": "|".join(sdgs),
            
            # Source/Journal
            "Source title": source_name,
            "Source": source_name,
            "ISSN": source_issn,
            
            # Abstract
            "Abstract": abstract,
            
            # References - as pipe-separated list for counting
            "References": "|".join(refs) if refs else "",
            "References Count": len(refs),
        }


class SicrisWorker(QThread):
    """Background worker that fetches a COBISS/SICRIS personal bibliography."""

    progress = pyqtSignal(int, str)
    finished = pyqtSignal(object, str)  # DataFrame, error

    def __init__(self, url, citation_source):
        super().__init__()
        self._url = url
        self._citation_source = citation_source

    def run(self):
        import tempfile
        src = (self._url or "").strip().strip('"')
        try:
            if os.path.isfile(src):
                # --- Local COBISS export (HTML/XML file already on disk) ---
                self.progress.emit(20, "Parsing local COBISS file...")
                from biblium.utilsbib_modules.cobiss_parser import (
                    parse_cobiss_html, records_to_dataframe,
                )
                records, _meta = parse_cobiss_html(
                    src,
                    default_citation_source=self._citation_source,
                    is_path=True,
                )
                df = records_to_dataframe(records)
                self.progress.emit(100, f"Loaded {len(df)} records from file")
                self.finished.emit(df, "")
                return

            # --- Remote COBISS / SICRIS URL ---
            parsed = urlparse(src)
            if not (parsed.scheme and parsed.netloc):
                self.finished.emit(
                    None,
                    "Not a valid URL or existing file. Paste the full address "
                    "(https://bib.cobiss.net/.../webBiblio/bibNNN_*.html) or "
                    "select an existing local .html file.")
                return

            self.progress.emit(15, "Connecting to COBISS/SICRIS...")
            from biblium.cobiss_api import fetch_personal_bibliography_to_csv
            tmp = os.path.join(tempfile.gettempdir(), "sicris_bibliography.csv")
            result = fetch_personal_bibliography_to_csv(
                src, tmp,
                default_citation_source=self._citation_source,
                verbose=False,
            )
            csv_path = getattr(result, "csv_path", None) or tmp
            self.progress.emit(80, "Reading records...")
            df = pd.read_csv(csv_path, encoding="utf-8")
            name = getattr(result, "researcher_name", None)
            self.progress.emit(100, f"Loaded {len(df)} records"
                               + (f" for {name}" if name else ""))
            self.finished.emit(df, "")
        except Exception as exc:  # noqa: BLE001
            logger.exception("SICRIS fetch failed")
            self.finished.emit(None, f"{type(exc).__name__}: {exc}")


class OWBibliographicData(OWWidget):
    """Load Bibliographic Data with preprocessing options."""
    
    name = "Bibliographic Data"
    description = "Load bibliometric data from files (one or several databases combined), OpenAlex API, or SICRIS/COBISS"
    icon = "icons/bibliographic_data.svg"
    priority = 10
    keywords = ["bibliometric", "scopus", "web of science", "openalex", "sicris", "cobiss",
                "merge", "combine", "deduplicate"]
    category = "Biblium"
    
    class Outputs:
        data = Output("Data", Table, default=True)
        overlap = Output("Source Overlap", Table,
                         doc="Records per combination of source databases "
                             "(only when databases are combined)")
    
    # Settings
    selected_sample = settings.Setting("none")
    dataset_domain = settings.Setting("")
    dataset_name = settings.Setting("")
    recent_files = settings.Setting([])
    selected_database = settings.Setting("Auto-detect")
    preprocess_level = settings.Setting(2)
    use_stopwords = settings.Setting(True)
    stopwords_file = settings.Setting("")
    selected_categories = settings.Setting([])
    extra_stopwords = settings.Setting("")
    user_stopwords_file = settings.Setting("")
    synonyms_text = settings.Setting("")
    
    # API settings
    api_email = settings.Setting("")
    api_query = settings.Setting("")
    api_search_by = settings.Setting(0)
    api_year_from = settings.Setting(2016)
    api_year_to = settings.Setting(2026)
    api_doc_type = settings.Setting(0)
    api_max_results = settings.Setting(200)
    api_open_access = settings.Setting(False)
    api_sort = settings.Setting(bibsources.DEFAULT_SORT)
    api_sort_secondary = settings.Setting("")

    # Combine-databases settings: [[path, database label], ...]
    merge_sources = settings.Setting([])
    merge_key = settings.Setting("doi")
    merge_columns = settings.Setting("union")

    # SICRIS / COBISS settings
    sicris_url = settings.Setting("")
    sicris_citation_source = settings.Setting("wos")
    
    want_main_area = False
    
    class Warning(OWWidget.Warning):
        no_biblium = Msg("Biblium not available")
        old_biblium = Msg("Biblium {} is installed; combining databases needs "
                          "biblium>={}. Upgrade with: pip install -U biblium")
    
    class Error(OWWidget.Error):
        load_error = Msg("Load error: {}")
        empty_data = Msg("No data loaded")
    
    class Information(OWWidget.Information):
        loaded = Msg("Loaded {:,} records with {} columns")
        combined = Msg("{}")
    
    def __init__(self):
        super().__init__()
        from orangebib.uihelp import visible_scrollbar; visible_scrollbar(self)
        self._data: Optional[pd.DataFrame] = None
        self._worker: Optional[FetchWorker] = None
        self._current_file: Optional[str] = None
        
        # Stopwords
        self._general_stopwords: List[str] = []
        self._specific_stopwords: Dict[str, List[str]] = {}
        self._user_stopwords: List[str] = []
        
        # Track widgets for syncing
        self._level_combos = []
        self._stopword_checks = []
        self._category_checkboxes: Dict[str, List[QCheckBox]] = {}
        self._extra_stopwords_edits = []
        self._user_sw_edits = []
        self._synonyms_edits = []
        
        if not HAS_BIBLIUM:
            self.Warning.no_biblium()
        elif not bibsources.biblium_is_current():
            self.Warning.old_biblium(bibsources.biblium_version() or "?",
                                     bibsources.MIN_BIBLIUM)
        
        self._load_stopwords()
        self._setup_gui()
    
    def _load_stopwords(self):
        """Load stopwords from Biblium."""
        if not HAS_BIBLIUM or not BIBLIUM_ADDITIONAL_DIR:
            return
        
        sw_path = os.path.join(BIBLIUM_ADDITIONAL_DIR, "stopwords.xlsx")
        if not os.path.exists(sw_path):
            return
        
        try:
            general_df = pd.read_excel(sw_path, sheet_name="general")
            col = general_df.columns[0] if len(general_df.columns) > 0 else None
            if col:
                self._general_stopwords = general_df[col].dropna().str.lower().tolist()
            
            specific_df = pd.read_excel(sw_path, sheet_name="specific")
            if "Category" in specific_df.columns:
                for cat in specific_df["Category"].unique():
                    if pd.notna(cat):
                        cat_df = specific_df[specific_df["Category"] == cat]
                        word_col = None
                        for c in ["Stopword", "Word", "Term"]:
                            if c in cat_df.columns:
                                word_col = c
                                break
                        if word_col is None and len(cat_df.columns) > 1:
                            word_col = cat_df.columns[1]
                        if word_col:
                            self._specific_stopwords[cat] = cat_df[word_col].dropna().str.lower().tolist()
            
            self.stopwords_file = sw_path
        except Exception as e:
            logger.error(f"Failed to load stopwords: {e}")
    
    def _setup_gui(self):
        """Build GUI."""
        self.tabs = QTabWidget()
        self.controlArea.layout().addWidget(self.tabs)
        
        self._create_load_tab()
        self._create_merge_tab()
        self._create_api_tab()
        self._create_sicris_tab()
        
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.controlArea.layout().addWidget(self.progress_bar)
        
        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.controlArea.layout().addWidget(self.status_label)
    
    @staticmethod
    def _scrollable(tab: QWidget) -> QScrollArea:
        """The page of a tab inside a scroll area, so that all of it can be
        reached when the window is lower than the page."""
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setWidget(tab)
        return area

    def _show_category_words(self, cat):
        """List the stopwords of one category in a small window."""
        from AnyQt.QtWidgets import QDialog, QDialogButtonBox
        words = sorted(self._specific_stopwords.get(cat, []))
        dlg = QDialog(self)
        dlg.setWindowTitle(f"{cat} — {len(words)} terms")
        lay = QVBoxLayout(dlg)
        view = QPlainTextEdit()
        view.setReadOnly(True)
        view.setPlainText("\n".join(words))
        lay.addWidget(view)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(dlg.reject)
        buttons.accepted.connect(dlg.accept)
        lay.addWidget(buttons)
        dlg.resize(360, 460)
        dlg.exec() if hasattr(dlg, "exec") else dlg.exec_()

    def _load_synonyms_file(self):
        """Add synonyms from a file prepared by the user to the box."""
        path, _ = QFileDialog.getOpenFileName(
            self, "Synonyms file", "",
            "Synonyms (*.txt *.csv *.xlsx *.xls);;All files (*)")
        if not path:
            return
        try:
            pairs = bibsources.read_synonyms(path)
        except Exception as e:  # noqa: BLE001
            self.Error.load_error(f"Could not read the synonyms file: {e}")
            return
        if not pairs:
            self.status_label.setText("No synonyms found in the file")
            return
        self.synonyms_text = bibsources.merge_synonyms_text(self.synonyms_text, pairs)
        for e in self._synonyms_edits:
            e.blockSignals(True)
            e.setPlainText(self.synonyms_text)
            e.blockSignals(False)
        self.status_label.setText(f"{len(pairs)} synonyms read from {os.path.basename(path)}")

    def _create_preprocessing_group(self) -> QGroupBox:
        """Create preprocessing options."""
        group = QGroupBox("Preprocessing Options")
        layout = QVBoxLayout(group)
        
        level_row = QHBoxLayout()
        level_row.addWidget(QLabel("Level:"))
        combo = QComboBox()
        for lvl, desc in PREPROCESS_LEVELS.items():
            combo.addItem(desc, lvl)
        combo.setCurrentIndex(self.preprocess_level)
        combo.currentIndexChanged.connect(self._on_level_changed)
        level_row.addWidget(combo)
        layout.addLayout(level_row)
        self._level_combos.append(combo)
        
        cb = QCheckBox("Apply stopwords")
        cb.setChecked(self.use_stopwords)
        cb.toggled.connect(self._on_stopwords_toggled)
        layout.addWidget(cb)
        self._stopword_checks.append(cb)
        
        return group
    
    def _create_keyword_processing_group(self) -> QGroupBox:
        """Create keyword processing options."""
        group = QGroupBox("Keyword Processing")
        layout = QVBoxLayout(group)
        
        # Stopwords file
        file_row = QHBoxLayout()
        file_row.addWidget(QLabel("Stopwords File:"))
        sw_edit = QLineEdit()
        sw_edit.setText(self.stopwords_file)
        sw_edit.setReadOnly(True)
        file_row.addWidget(sw_edit)
        browse_btn = QPushButton("Browse")
        browse_btn.clicked.connect(self._browse_stopwords)
        file_row.addWidget(browse_btn)
        layout.addLayout(file_row)
        
        # General stopwords count
        n_gen = len(self._general_stopwords)
        if n_gen > 0:
            lbl = QLabel(f"✓ General stopwords: {n_gen} terms (always applied)")
            lbl.setStyleSheet("color: green;")
            layout.addWidget(lbl)
        
        # Specific categories
        if self._specific_stopwords:
            layout.addWidget(QLabel(f"<b>Specific categories ({len(self._specific_stopwords)}):</b>"))
            
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setMaximumHeight(170)
            scroll.setFrameShape(QFrame.NoFrame)
            
            cat_widget = QWidget()
            cat_layout = QVBoxLayout(cat_widget)
            cat_layout.setContentsMargins(0, 0, 0, 0)
            cat_layout.setSpacing(2)
            
            for cat, words in sorted(self._specific_stopwords.items()):
                cb = QCheckBox(f"{cat} ({len(words)} terms)")
                cb.setChecked(cat in self.selected_categories)
                cb.toggled.connect(lambda checked, c=cat: self._on_category_toggled(c, checked))
                # what is in the category: a sample on hover, all words on click
                sample = ", ".join(sorted(words)[:40])
                cb.setToolTip(sample + (", …" if len(words) > 40 else ""))
                row = QHBoxLayout()
                row.setContentsMargins(0, 0, 0, 0)
                row.addWidget(cb, 1)
                show = QPushButton("Show")
                show.setFixedWidth(52)
                show.setToolTip(f"List the {len(words)} terms of this category")
                show.clicked.connect(lambda _=False, c=cat: self._show_category_words(c))
                row.addWidget(show)
                cat_layout.addLayout(row)
                if cat not in self._category_checkboxes:
                    self._category_checkboxes[cat] = []
                self._category_checkboxes[cat].append(cb)
            
            cat_layout.addStretch()
            scroll.setWidget(cat_widget)
            layout.addWidget(scroll)
            
            btn_row = QHBoxLayout()
            sel_all = QPushButton("Select All")
            sel_all.clicked.connect(self._select_all_categories)
            btn_row.addWidget(sel_all)
            desel_all = QPushButton("Deselect All")
            desel_all.clicked.connect(self._deselect_all_categories)
            btn_row.addWidget(desel_all)
            btn_row.addStretch()
            layout.addLayout(btn_row)
        
        # User stopwords file
        layout.addWidget(QLabel("User stopwords file:"))
        user_row = QHBoxLayout()
        user_edit = QLineEdit()
        user_edit.setText(self.user_stopwords_file)
        user_edit.setPlaceholderText("Text file with one stopword per line...")
        user_edit.setReadOnly(True)
        user_row.addWidget(user_edit)
        self._user_sw_edits.append(user_edit)
        
        user_browse = QPushButton("Browse")
        user_browse.clicked.connect(self._browse_user_stopwords)
        user_row.addWidget(user_browse)
        user_clear = QPushButton("Clear")
        user_clear.clicked.connect(self._clear_user_stopwords)
        user_row.addWidget(user_clear)
        layout.addLayout(user_row)
        
        # Extra stopwords
        layout.addWidget(QLabel("Extra stopwords (comma-separated):"))
        extra_edit = QLineEdit()
        extra_edit.setText(self.extra_stopwords)
        extra_edit.setPlaceholderText("word1, word2, word3...")
        extra_edit.textChanged.connect(self._on_extra_changed)
        layout.addWidget(extra_edit)
        self._extra_stopwords_edits.append(extra_edit)
        
        # Synonyms
        syn_row = QHBoxLayout()
        syn_row.addWidget(QLabel("Synonyms (old=new, one per line):"))
        syn_row.addStretch()
        syn_load = QPushButton("Load from file…")
        syn_load.setToolTip(
            "Adds synonyms from your own file to the box below.\n"
            "Text file: one pair per line, old=new.\n"
            "Spreadsheet (.xlsx) or .csv: the term in the first column, its replacement in the second.")
        syn_load.clicked.connect(self._load_synonyms_file)
        syn_row.addWidget(syn_load)
        layout.addLayout(syn_row)
        syn_edit = QPlainTextEdit()
        syn_edit.setPlainText(self.synonyms_text)
        syn_edit.setMaximumHeight(70)
        syn_edit.setPlaceholderText("machine learning=ML")
        syn_edit.textChanged.connect(self._on_synonyms_changed)
        layout.addWidget(syn_edit)
        self._synonyms_edits.append(syn_edit)
        
        return group
    
    def _on_level_changed(self, index):
        sender = self.sender()
        lvl = sender.itemData(index)
        self.preprocess_level = lvl
        for c in self._level_combos:
            if c != sender:
                c.blockSignals(True)
                c.setCurrentIndex(index)
                c.blockSignals(False)
    
    def _on_stopwords_toggled(self, checked):
        self.use_stopwords = checked
        sender = self.sender()
        for cb in self._stopword_checks:
            if cb != sender:
                cb.blockSignals(True)
                cb.setChecked(checked)
                cb.blockSignals(False)
    
    def _on_category_toggled(self, cat, checked):
        if checked and cat not in self.selected_categories:
            self.selected_categories = self.selected_categories + [cat]
        elif not checked and cat in self.selected_categories:
            self.selected_categories = [c for c in self.selected_categories if c != cat]
        for cb in self._category_checkboxes.get(cat, []):
            cb.blockSignals(True)
            cb.setChecked(checked)
            cb.blockSignals(False)
    
    def _select_all_categories(self):
        self.selected_categories = list(self._specific_stopwords.keys())
        for cbs in self._category_checkboxes.values():
            for cb in cbs:
                cb.blockSignals(True)
                cb.setChecked(True)
                cb.blockSignals(False)
    
    def _deselect_all_categories(self):
        self.selected_categories = []
        for cbs in self._category_checkboxes.values():
            for cb in cbs:
                cb.blockSignals(True)
                cb.setChecked(False)
                cb.blockSignals(False)
    
    def _on_extra_changed(self):
        sender = self.sender()
        text = sender.text()
        self.extra_stopwords = text
        for e in self._extra_stopwords_edits:
            if e != sender:
                e.blockSignals(True)
                e.setText(text)
                e.blockSignals(False)
    
    def _on_synonyms_changed(self):
        sender = self.sender()
        text = sender.toPlainText()
        self.synonyms_text = text
        for e in self._synonyms_edits:
            if e != sender:
                e.blockSignals(True)
                e.setPlainText(text)
                e.blockSignals(False)
    
    def _browse_stopwords(self):
        path, _ = QFileDialog.getOpenFileName(self, "Stopwords File", "", "Excel (*.xlsx);;All (*)")
        if path:
            self.stopwords_file = path
    
    def _browse_user_stopwords(self):
        path, _ = QFileDialog.getOpenFileName(self, "User Stopwords", "", "Text (*.txt);;All (*)")
        if path:
            self.user_stopwords_file = path
            for e in self._user_sw_edits:
                e.setText(path)
            self._load_user_stopwords()
    
    def _clear_user_stopwords(self):
        self.user_stopwords_file = ""
        for e in self._user_sw_edits:
            e.clear()
        self._user_stopwords = []
    
    def _load_user_stopwords(self):
        if not self.user_stopwords_file or not os.path.exists(self.user_stopwords_file):
            self._user_stopwords = []
            return
        try:
            with open(self.user_stopwords_file, 'r', encoding='utf-8') as f:
                self._user_stopwords = [line.strip().lower() for line in f if line.strip()]
        except Exception:
            self._user_stopwords = []
    
    def _get_all_stopwords(self) -> List[str]:
        stopwords = set(self._general_stopwords)
        for cat in self.selected_categories:
            if cat in self._specific_stopwords:
                stopwords.update(self._specific_stopwords[cat])
        stopwords.update(self._user_stopwords)
        if self.extra_stopwords.strip():
            extra = [w.strip().lower() for w in self.extra_stopwords.split(",") if w.strip()]
            stopwords.update(extra)
        return list(stopwords)
    
    def _create_load_tab(self):
        """Create Load Data tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(8, 8, 8, 8)
        
        # Sample datasets
        samples_group = QGroupBox("Sample Datasets")
        samples_layout = QVBoxLayout(samples_group)
        self.sample_buttons = QButtonGroup(self)
        for key, info in SAMPLE_DATASETS.items():
            text = info["name"]
            if info["records"]:
                text += f" ({info['records']})"
            rb = QRadioButton(text)
            rb.setProperty("sample_key", key)
            self.sample_buttons.addButton(rb)
            samples_layout.addWidget(rb)
            if key == self.selected_sample:
                rb.setChecked(True)
        self.sample_buttons.buttonClicked.connect(self._on_sample_selected)
        
        # Domain datasets: catalogue of small OpenAlex samples in Biblium.
        self._catalogue = bibsources.dataset_catalogue()
        self.domain_combo = QComboBox()
        self.dataset_combo = QComboBox()
        self.dataset_note = QLabel("")
        self.dataset_note.setWordWrap(True)
        self.dataset_note.setStyleSheet("color: gray; font-size: 10px;")
        if self._catalogue:
            domains = bibsources.dataset_domains()
            self.domain_combo.addItems(domains)
            if self.dataset_domain in domains:
                self.domain_combo.setCurrentText(self.dataset_domain)
            self.domain_combo.currentTextChanged.connect(self._on_domain_changed)
            self.dataset_combo.currentIndexChanged.connect(self._on_dataset_changed)
            cat_grid = QGridLayout()
            cat_grid.addWidget(QLabel("Domain:"), 0, 0)
            cat_grid.addWidget(self.domain_combo, 0, 1)
            cat_grid.addWidget(QLabel("Dataset:"), 1, 0)
            cat_grid.addWidget(self.dataset_combo, 1, 1)
            cat_grid.addWidget(self.dataset_note, 2, 0, 1, 2)
            cat_grid.setColumnStretch(1, 1)
            samples_layout.addLayout(cat_grid)
            self._fill_dataset_combo()
        else:
            for btn in self.sample_buttons.buttons():
                if btn.property("sample_key") == "catalogue":
                    btn.setEnabled(False)
                    btn.setToolTip(f"Needs biblium>={bibsources.MIN_BIBLIUM}")
        layout.addWidget(samples_group)
        
        # File selection
        file_group = QGroupBox("Load from File")
        file_layout = QGridLayout(file_group)
        file_layout.addWidget(QLabel("File:"), 0, 0)
        self.file_edit = QLineEdit()
        self.file_edit.setReadOnly(True)
        self.file_edit.setPlaceholderText("No file selected...")
        file_layout.addWidget(self.file_edit, 0, 1)
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self._browse_file)
        file_layout.addWidget(browse_btn, 0, 2)
        
        file_layout.addWidget(QLabel("Database:"), 1, 0)
        self.db_combo = QComboBox()
        self.db_combo.addItems(list(DATABASE_OPTIONS.keys()))
        self.db_combo.setCurrentText(self.selected_database)
        self.db_combo.currentTextChanged.connect(lambda t: setattr(self, "selected_database", t))
        file_layout.addWidget(self.db_combo, 1, 1, 1, 2)
        layout.addWidget(file_group)
        
        layout.addWidget(self._create_preprocessing_group())
        layout.addWidget(self._create_keyword_processing_group())
        
        self.load_btn = QPushButton("📂 Load Dataset")
        self.load_btn.setMinimumHeight(40)
        self.load_btn.setStyleSheet("font-weight: bold;")
        self.load_btn.clicked.connect(self._load_data)
        layout.addWidget(self.load_btn)
        
        layout.addStretch()
        self.tabs.addTab(self._scrollable(tab), "📂 Load Data")
    
    def _create_api_tab(self):
        """Create API tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(8, 8, 8, 8)
        
        # Search Query
        search_group = QGroupBox("🔍 Search Query")
        search_layout = QGridLayout(search_group)
        
        search_layout.addWidget(QLabel("Search By:"), 0, 0)
        self.search_by_combo = QComboBox()
        self.search_by_combo.addItems(SEARCH_BY_OPTIONS)
        idx = self.api_search_by if isinstance(self.api_search_by, int) else 0
        self.search_by_combo.setCurrentIndex(idx)
        self.search_by_combo.currentIndexChanged.connect(self._on_search_by_changed)
        search_layout.addWidget(self.search_by_combo, 0, 1)
        
        search_layout.addWidget(QLabel("Query:"), 1, 0)
        self.query_edit = QLineEdit()
        self.query_edit.setText(self.api_query)
        self.query_edit.textChanged.connect(lambda t: setattr(self, "api_query", t))
        search_layout.addWidget(self.query_edit, 1, 1)
        
        self.query_hint = QLabel()
        self.query_hint.setStyleSheet("color: gray; font-size: 10px;")
        search_layout.addWidget(self.query_hint, 2, 0, 1, 2)
        self._update_query_hint()
        
        layout.addWidget(search_group)
        
        # Filters
        filters_group = QGroupBox("⚙️ Filters")
        filters_layout = QGridLayout(filters_group)
        
        filters_layout.addWidget(QLabel("Years:"), 0, 0)
        year_row = QHBoxLayout()
        self.year_from = QSpinBox()
        self.year_from.setRange(1900, 2030)
        self.year_from.setValue(self.api_year_from)
        self.year_from.valueChanged.connect(lambda v: setattr(self, "api_year_from", v))
        year_row.addWidget(self.year_from)
        year_row.addWidget(QLabel("to"))
        self.year_to = QSpinBox()
        self.year_to.setRange(1900, 2030)
        self.year_to.setValue(self.api_year_to)
        self.year_to.valueChanged.connect(lambda v: setattr(self, "api_year_to", v))
        year_row.addWidget(self.year_to)
        year_row.addStretch()
        filters_layout.addLayout(year_row, 0, 1)
        
        filters_layout.addWidget(QLabel("Doc Type:"), 1, 0)
        self.doc_type_combo = QComboBox()
        self.doc_type_combo.addItems(DOC_TYPE_OPTIONS)
        idx = self.api_doc_type if isinstance(self.api_doc_type, int) else 0
        self.doc_type_combo.setCurrentIndex(idx)
        self.doc_type_combo.currentIndexChanged.connect(lambda i: setattr(self, "api_doc_type", i))
        filters_layout.addWidget(self.doc_type_combo, 1, 1)
        
        filters_layout.addWidget(QLabel("Max Results:"), 2, 0)
        self.max_spin = QSpinBox()
        self.max_spin.setRange(10, 10000)
        self.max_spin.setValue(self.api_max_results)
        self.max_spin.valueChanged.connect(lambda v: setattr(self, "api_max_results", v))
        filters_layout.addWidget(self.max_spin, 2, 1)
        
        # Which records are returned when Max Results is below the number
        # of matching records.
        filters_layout.addWidget(QLabel("Order by:"), 3, 0)
        self.sort_combo = QComboBox()
        for key in bibsources.sort_keys():
            self.sort_combo.addItem(bibsources.sort_label(key), key)
        idx = self.sort_combo.findData(self.api_sort)
        self.sort_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.sort_combo.setToolTip(
            "Decides which records are fetched when there are more matching "
            "records than Max Results.\nRelevance needs a keyword query; "
            "without one the most cited records are returned.\n"
            "Random sample is seeded, so repeating the query returns the same sample.")
        self.sort_combo.currentIndexChanged.connect(self._on_sort_changed)
        filters_layout.addWidget(self.sort_combo, 3, 1)
        
        filters_layout.addWidget(QLabel("Then by:"), 4, 0)
        self.sort2_combo = QComboBox()
        self.sort2_combo.addItem(bibsources.NO_SECONDARY, "")
        for key in bibsources.secondary_keys():
            self.sort2_combo.addItem(bibsources.sort_label(key), key)
        idx = self.sort2_combo.findData(self.api_sort_secondary)
        self.sort2_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.sort2_combo.setToolTip("Optional second criterion that orders records "
                                    "with equal values of the first one.")
        self.sort2_combo.currentIndexChanged.connect(self._on_sort_changed)
        filters_layout.addWidget(self.sort2_combo, 4, 1)
        self._on_sort_changed()
        
        self.oa_check = QCheckBox("Open Access only")
        self.oa_check.setChecked(self.api_open_access)
        self.oa_check.toggled.connect(lambda c: setattr(self, "api_open_access", c))
        filters_layout.addWidget(self.oa_check, 5, 0, 1, 2)
        
        layout.addWidget(filters_group)
        
        # Email
        email_row = QHBoxLayout()
        email_row.addWidget(QLabel("Email:"))
        self.email_edit = QLineEdit()
        self.email_edit.setText(self.api_email)
        self.email_edit.setPlaceholderText("your@email.com (optional)")
        self.email_edit.textChanged.connect(lambda t: setattr(self, "api_email", t))
        email_row.addWidget(self.email_edit)
        layout.addLayout(email_row)
        
        # OpenAlex API key: kept in the system credential store, never in the
        # widget settings, so it is not written into saved workflows.
        key_row = QHBoxLayout()
        key_row.addWidget(QLabel("OpenAlex API key:"))
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setEchoMode(
            getattr(QLineEdit, "EchoMode", QLineEdit).Password)  # PyQt5 and PyQt6
        self.api_key_edit.setText(bibsources.stored_openalex_key())
        self.api_key_edit.setPlaceholderText("required by OpenAlex; free at openalex.org")
        self.api_key_edit.setToolTip(
            bibsources.OPENALEX_KEY_HINT + "\nThe key is stored in the system "
            "credential store, not in the workflow file. The environment "
            f"variable {bibsources.OPENALEX_KEY_ENV} is used when the field is empty.")
        self.api_key_edit.editingFinished.connect(
            lambda: bibsources.store_openalex_key(self.api_key_edit.text()))
        key_row.addWidget(self.api_key_edit)
        layout.addLayout(key_row)
        
        layout.addWidget(self._create_preprocessing_group())
        layout.addWidget(self._create_keyword_processing_group())
        
        # Fetch button
        self.fetch_btn = QPushButton("🌐 Fetch from OpenAlex")
        self.fetch_btn.setMinimumHeight(40)
        self.fetch_btn.setStyleSheet("font-weight: bold;")
        self.fetch_btn.clicked.connect(self._fetch_api)
        self.fetch_btn.setEnabled(HAS_REQUESTS)
        if not HAS_REQUESTS:
            self.fetch_btn.setToolTip("Install 'requests' package")
        layout.addWidget(self.fetch_btn)
        
        layout.addStretch()
        self.tabs.addTab(self._scrollable(tab), "🌐 API")
    
    # ------------------------------------------------------------------
    # Combine exports from several databases (biblium.merge, Biblium 2.19.1)
    # ------------------------------------------------------------------
    N_MERGE_ROWS = 6          # rows shown to begin with
    MAX_MERGE_ROWS = 40
    
    def _create_merge_tab(self):
        """Create the Combine Databases tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(8, 8, 8, 8)
        
        info = QLabel(
            "Combine exports of the <b>same search from several databases</b> "
            "into one de-duplicated dataset. Choose a file and its database "
            "in two or more rows. Several files of the same database (a search "
            "exported in parts) are allowed; they are put together first.")
        info.setWordWrap(True)
        layout.addWidget(info)
        
        # Stored settings -> exactly N_MERGE_ROWS [path, database] pairs.
        labels = list(bibsources.MERGE_DATABASES)
        rows = []
        for item in list(self.merge_sources or [])[:self.MAX_MERGE_ROWS]:
            try:
                path, label = str(item[0] or ""), str(item[1] or "")
            except (TypeError, IndexError):
                path, label = "", ""
            rows.append([path, label if label in labels else ""])
        while len(rows) < self.N_MERGE_ROWS:
            rows.append(["", labels[len(rows) % len(labels)]])
        self.merge_sources = rows
        
        src_group = QGroupBox("Sources")
        grid = QGridLayout(src_group)
        self._merge_grid = grid
        self._merge_db_combos = []
        self._merge_file_edits = []
        for i, (path, label) in enumerate(rows):
            self._add_merge_row(i, path, label)
        grid.setColumnStretch(1, 1)
        layout.addWidget(src_group)
        add_row = QPushButton("+ Add another source")
        add_row.setToolTip("Adds a row for one more file")
        add_row.clicked.connect(self._append_merge_row)
        layout.addWidget(add_row)
        self._merge_add_btn = add_row

        
        opt_group = QGroupBox("Matching")
        opt = QGridLayout(opt_group)
        opt.addWidget(QLabel("Match records by:"), 0, 0)
        self.merge_key_combo = QComboBox()
        for label, key in bibsources.MATCH_KEYS.items():
            self.merge_key_combo.addItem(label, key)
        idx = self.merge_key_combo.findData(self.merge_key)
        self.merge_key_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.merge_key_combo.setToolTip(
            "Records with the same key are treated as one document and merged.\n"
            "With DOI alone, records without a DOI are never matched.")
        self.merge_key_combo.currentIndexChanged.connect(
            lambda _: setattr(self, "merge_key",
                              self.merge_key_combo.currentData() or "doi"))
        opt.addWidget(self.merge_key_combo, 0, 1)
        
        opt.addWidget(QLabel("Keep:"), 1, 0)
        self.merge_cols_combo = QComboBox()
        for label, key in bibsources.COLUMN_POLICIES.items():
            self.merge_cols_combo.addItem(label, key)
        idx = self.merge_cols_combo.findData(self.merge_columns)
        self.merge_cols_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.merge_cols_combo.setToolTip(
            "Union keeps every column of every source; cells are empty where "
            "a database does not provide the field.\nIntersection keeps only "
            "the columns present in all sources.")
        self.merge_cols_combo.currentIndexChanged.connect(
            lambda _: setattr(self, "merge_columns",
                              self.merge_cols_combo.currentData() or "union"))
        opt.addWidget(self.merge_cols_combo, 1, 1)
        opt.setColumnStretch(1, 1)
        layout.addWidget(opt_group)
        
        layout.addWidget(self._create_preprocessing_group())
        layout.addWidget(self._create_keyword_processing_group())
        
        self.merge_btn = QPushButton("🔗 Combine Databases")
        self.merge_btn.setMinimumHeight(40)
        self.merge_btn.setStyleSheet("font-weight: bold;")
        self.merge_btn.clicked.connect(self._combine_data)
        self.merge_btn.setEnabled(HAS_BIBLIUM)
        if not HAS_BIBLIUM:
            self.merge_btn.setToolTip(
                f"Install biblium>={bibsources.MIN_BIBLIUM}")
        layout.addWidget(self.merge_btn)
        
        layout.addStretch()
        self.tabs.addTab(self._scrollable(tab), "🔗 Combine")
    
    def _add_merge_row(self, i, path, label):
        """One row of the Sources box: database, file, Browse, remove."""
        labels = list(bibsources.MERGE_DATABASES)
        grid = self._merge_grid
        combo = QComboBox()
        combo.addItems(labels)
        if label in labels:
            combo.setCurrentText(label)
        else:
            self.merge_sources[i][1] = combo.currentText()
        combo.currentTextChanged.connect(
            lambda text, i=i: self._on_merge_db_changed(i, text))
        grid.addWidget(combo, i, 0)
        self._merge_db_combos.append(combo)

        edit = QLineEdit()
        edit.setReadOnly(True)
        edit.setPlaceholderText("No file selected...")
        edit.setText(path)
        edit.setToolTip(path)
        grid.addWidget(edit, i, 1)
        self._merge_file_edits.append(edit)

        browse = QPushButton("Browse...")
        browse.clicked.connect(lambda _=False, i=i: self._browse_merge_file(i))
        grid.addWidget(browse, i, 2)

        clear = QPushButton("✕")
        clear.setFixedWidth(28)
        clear.setToolTip("Remove this source")
        clear.clicked.connect(lambda _=False, i=i: self._set_merge_file(i, ""))
        grid.addWidget(clear, i, 3)

    def _append_merge_row(self):
        """A further row, with the database of the last row preselected."""
        i = len(self.merge_sources)
        if i >= self.MAX_MERGE_ROWS:
            return
        last = self.merge_sources[-1][1] if self.merge_sources else ""
        self.merge_sources = list(self.merge_sources) + [["", last]]
        self._add_merge_row(i, "", last)
        if len(self.merge_sources) >= self.MAX_MERGE_ROWS:
            self._merge_add_btn.setEnabled(False)

    def _on_merge_db_changed(self, row, text):
        self.merge_sources[row][1] = text
    
    def _set_merge_file(self, row, path):
        self.merge_sources[row][0] = path
        self._merge_file_edits[row].setText(path)
        self._merge_file_edits[row].setToolTip(path)
    
    def _browse_merge_file(self, row):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open File", "",
            "All Supported (*.csv *.xlsx *.xls *.txt *.bib *.ris *.nbib *.json);;All (*)"
        )
        if not path:
            return
        self._set_merge_file(row, path)
        guess = bibsources.guess_database(path)
        if guess:
            self._merge_db_combos[row].setCurrentText(guess)
    
    def _combine_data(self):
        """Combine the selected exports into one de-duplicated dataset."""
        self.Error.clear()
        self.Information.clear()
        
        if self.user_stopwords_file:
            self._load_user_stopwords()
        
        chosen = [(path, label) for path, label in self.merge_sources if path]
        if len(chosen) < 2:
            self.Error.load_error("Select at least two files to combine")
            return
        missing = [path for path, _ in chosen if not os.path.exists(path)]
        if missing:
            self.Error.load_error(f"File not found: {missing[0]}")
            return
        
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(10)
        self.status_label.setText("Combining...")
        self.merge_btn.setEnabled(False)
        QApplication.processEvents()
        
        try:
            merged, report = bibsources.combine_sources(
                chosen, key=self.merge_key, columns=self.merge_columns)
            self.progress_bar.setValue(60)
            
            # Same preprocessing as for a single file. The merged frame uses
            # Scopus-like column names and the "; " separator.
            df = merged
            try:
                bib = BiblioAnalysis(df=merged, db="scopus", res_folder=None)
                df = self._biblium_preprocess(bib)
            except Exception as e:  # noqa: BLE001
                logger.warning(f"Biblium preprocessing of merged data failed: {e}")
            
            self.progress_bar.setValue(80)
            df = self._apply_text_processing(df)
            
            self._data = df
            self._send_output()
            try:
                self.Outputs.overlap.send(self._df_to_table(report["overlap"]))
            except Exception:  # noqa: BLE001
                self.Outputs.overlap.send(None)
            
            self.progress_bar.setValue(100)
            summary = bibsources.merge_summary(report)
            self.Information.combined(summary)
            self.status_label.setText(f"✓ {summary}")
        
        except Exception as e:  # noqa: BLE001
            self.Error.load_error(str(e))
            self.status_label.setText(f"Error: {e}")
        
        finally:
            self.progress_bar.setVisible(False)
            self.merge_btn.setEnabled(HAS_BIBLIUM)
    
    def _on_search_by_changed(self, idx):
        self.api_search_by = idx
        self._update_query_hint()
    
    def _on_sort_changed(self, *_):
        self.api_sort = self.sort_combo.currentData() or bibsources.DEFAULT_SORT
        # A tie-breaker has no meaning for a random sample.
        self.sort2_combo.setEnabled(self.api_sort != "random")
        self.api_sort_secondary = self.sort2_combo.currentData() or ""
    
    def _update_query_hint(self):
        st = self.search_by_combo.currentText()
        hints = {
            "Keywords": 'e.g., "machine learning" AND neural',
            "Author": "e.g., John Smith or 0000-0002-1234-5678",
            "Institution": "e.g., Harvard University",
            "ISSN/Journal": "e.g., Nature or 0028-0836",
            "DOI List": "e.g., 10.1000/xyz, 10.1000/abc",
        }
        self.query_hint.setText(hints.get(st, ""))
    
    def _fill_dataset_combo(self):
        """Show the datasets of the chosen domain."""
        domain = self.domain_combo.currentText()
        self.dataset_domain = domain
        wanted = self.dataset_name
        self.dataset_combo.blockSignals(True)
        self.dataset_combo.clear()
        for entry in self._catalogue:
            if entry["domain"] == domain:
                self.dataset_combo.addItem(entry["title"], entry["name"])
        idx = self.dataset_combo.findData(wanted)
        self.dataset_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.dataset_combo.blockSignals(False)
        self._on_dataset_changed()
    
    def _on_domain_changed(self, *_):
        self._fill_dataset_combo()
    
    def _on_dataset_changed(self, *_):
        name = self.dataset_combo.currentData() or ""
        self.dataset_name = name
        entry = next((e for e in self._catalogue if e["name"] == name), None)
        if entry is None:
            self.dataset_note.setText("")
            return
        if bibsources.dataset_file(name):
            where = "On this computer."
        else:
            where = ("Downloaded from OpenAlex on first use (needs the "
                     "OpenAlex API key from the API tab), then kept on this computer.")
        self.dataset_note.setText(f"{entry['description']} {where}")
    
    def _on_sample_selected(self, btn):
        key = btn.property("sample_key")
        self.selected_sample = key
        if key != "none":
            self.file_edit.clear()
            self._current_file = None
    
    def _browse_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open File", "", 
            "All Supported (*.csv *.xlsx *.txt *.bib);;All (*)"
        )
        if path:
            self.file_edit.setText(path)
            self._current_file = path
            for btn in self.sample_buttons.buttons():
                if btn.property("sample_key") == "none":
                    btn.setChecked(True)
                    break
            self.selected_sample = "none"
    
    def _browse_sicris_file(self):
        """Pick a locally downloaded COBISS bibliography file."""
        path, _ = QFileDialog.getOpenFileName(
            self, "Select COBISS bibliography file", "",
            "COBISS export (*.html *.htm *.xml);;All files (*)")
        if path:
            self.sicris_url = path
            self.sicris_url_edit.setText(path)

    def _create_sicris_tab(self):
        """Create the SICRIS / COBISS personal-bibliography loader tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(8, 8, 8, 8)

        info = QLabel(
            "Load a researcher's personal bibliography from "
            "<b>SICRIS / COBISS</b>. Either paste the full bibliography "
            "<b>URL</b> (https://bib.cobiss.net/.../webBiblio/bibNNN_*.html) "
            "or <b>Browse</b> to an already-downloaded .html file."
        )
        info.setWordWrap(True)
        layout.addWidget(info)

        url_group = QGroupBox("Source")
        url_layout = QGridLayout(url_group)
        url_layout.addWidget(QLabel("Bibliography URL:"), 0, 0)
        self.sicris_url_edit = QLineEdit()
        self.sicris_url_edit.setText(self.sicris_url)
        self.sicris_url_edit.setPlaceholderText(
            "https://bib.cobiss.net/... URL  or  C:/path/to/bibNNN_*.html")
        self.sicris_url_edit.textChanged.connect(
            lambda t: setattr(self, "sicris_url", t))
        url_layout.addWidget(self.sicris_url_edit, 0, 1)
        sicris_browse = QPushButton("Browse...")
        sicris_browse.clicked.connect(self._browse_sicris_file)
        url_layout.addWidget(sicris_browse, 0, 2)

        url_layout.addWidget(QLabel("Citation source:"), 1, 0)
        self.sicris_source_combo = QComboBox()
        self.sicris_source_combo.addItems(["wos", "scopus"])
        idx = self.sicris_source_combo.findText(self.sicris_citation_source)
        self.sicris_source_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.sicris_source_combo.currentTextChanged.connect(
            lambda t: setattr(self, "sicris_citation_source", t))
        url_layout.addWidget(self.sicris_source_combo, 1, 1)
        layout.addWidget(url_group)

        layout.addWidget(self._create_preprocessing_group())
        layout.addWidget(self._create_keyword_processing_group())

        self.sicris_btn = QPushButton("🇸🇮 Fetch from SICRIS / COBISS")
        self.sicris_btn.setMinimumHeight(40)
        self.sicris_btn.setStyleSheet("font-weight: bold;")
        self.sicris_btn.clicked.connect(self._fetch_sicris)
        self.sicris_btn.setEnabled(True)
        if not HAS_COBISS:
            self.sicris_btn.setToolTip(
                "Online fetch needs biblium.cobiss_api. Import failed:\n"
                + (COBISS_IMPORT_ERROR or "unknown")
                + "\nLocal .html files can still be parsed if biblium is installed.")
        layout.addWidget(self.sicris_btn)

        layout.addStretch()
        self.tabs.addTab(self._scrollable(tab), "🇸🇮 SICRIS")

    def _fetch_sicris(self):
        """Fetch a personal bibliography from SICRIS / COBISS."""
        self.Error.clear()
        self.Information.clear()

        url = (self.sicris_url or "").strip().strip('"')
        if not url:
            self.Error.load_error(
                "Enter a SICRIS/COBISS URL or browse to a local .html file")
            return
        # Online fetch needs cobiss_api; local files only need the parser.
        import os as _os
        if not HAS_COBISS and not _os.path.isfile(url):
            self.Error.load_error(
                "Online fetch unavailable (biblium.cobiss_api import failed): "
                + (COBISS_IMPORT_ERROR or "unknown")
                + ". You can still Browse to a downloaded .html file.")
            return

        if self.user_stopwords_file:
            self._load_user_stopwords()

        if self._worker and self._worker.isRunning():
            self._worker.cancel() if hasattr(self._worker, "cancel") else None
            self._worker.wait(1000)

        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.status_label.setText("Starting SICRIS fetch...")
        self.sicris_btn.setEnabled(False)
        self.load_btn.setEnabled(False)
        if hasattr(self, "fetch_btn"):
            self.fetch_btn.setEnabled(False)

        self._worker = SicrisWorker(url, self.sicris_citation_source)
        self._worker.progress.connect(self._on_fetch_progress, Qt.QueuedConnection)
        self._worker.finished.connect(self._on_sicris_finished, Qt.QueuedConnection)
        self._worker.start()

    def _on_sicris_finished(self, result, error):
        self.sicris_btn.setEnabled(HAS_COBISS)
        if hasattr(self, "fetch_btn"):
            self.fetch_btn.setEnabled(HAS_REQUESTS)
        self._on_fetch_finished(result, error)

    def _load_data(self):
        """Load from file."""
        self.Error.clear()
        self.Information.clear()
        
        if self.user_stopwords_file:
            self._load_user_stopwords()
        
        if self._current_file:
            filepath = self._current_file
            db = DATABASE_OPTIONS.get(self.selected_database, "")
        elif self.selected_sample == "catalogue":
            name = self.dataset_name
            if not name:
                self.Error.load_error("Choose a domain dataset")
                return
            filepath = bibsources.dataset_file(name)
            if filepath is None:
                self.status_label.setText("Downloading the dataset from OpenAlex...")
                QApplication.processEvents()
                try:
                    filepath = bibsources.download_dataset(
                        name, api_key=self.api_key_edit.text())
                except Exception as e:  # noqa: BLE001
                    self.Error.load_error(str(e))
                    self.status_label.setText(f"Error: {e}")
                    return
                self._on_dataset_changed()
            db = "oa"
        elif self.selected_sample != "none":
            if not HAS_BIBLIUM:
                self.Error.load_error("Biblium required for samples")
                return
            info = SAMPLE_DATASETS[self.selected_sample]
            filepath = os.path.join(BIBLIUM_DATA_DIR, info["filename"])
            db = info["db"]
        else:
            self.Error.load_error("No file selected")
            return
        
        if not os.path.exists(filepath):
            self.Error.load_error(f"File not found: {filepath}")
            return
        
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(10)
        self.status_label.setText("Loading...")
        self.load_btn.setEnabled(False)
        QApplication.processEvents()
        
        try:
            df = None
            if HAS_BIBLIUM:
                try:
                    bib = BiblioAnalysis(filepath, db=db or "")
                    df = self._biblium_preprocess(bib)
                except Exception as e:
                    logger.warning(f"Biblium failed: {e}")
            
            if df is None:
                ext = Path(filepath).suffix.lower()
                if ext == ".csv":
                    df = pd.read_csv(filepath, encoding="utf-8", on_bad_lines="skip")
                elif ext in [".xlsx", ".xls"]:
                    df = pd.read_excel(filepath)
                else:
                    df = pd.read_csv(filepath, sep="\t", encoding="utf-8", on_bad_lines="skip")
            
            self.progress_bar.setValue(70)
            df = self._apply_text_processing(df)
            
            self.progress_bar.setValue(90)
            self._data = df
            self._send_output()
            self.Outputs.overlap.send(None)
            
            self.progress_bar.setValue(100)
            self.Information.loaded(len(df), len(df.columns))
            self.status_label.setText(f"✓ Loaded {len(df):,} records")
            
        except Exception as e:
            self.Error.load_error(str(e))
            self.status_label.setText(f"Error: {e}")
        
        finally:
            self.progress_bar.setVisible(False)
            self.load_btn.setEnabled(True)
    
    def _biblium_preprocess(self, bib):
        """Optional Biblium preprocessing steps, shared by single-file and
        combined loading. Steps the installed Biblium does not provide are
        skipped."""
        if self.preprocess_level >= 1:
            try:
                bib.add_countries()
                bib.add_labels()
            except Exception:  # noqa: BLE001
                pass
        if self.preprocess_level >= 2 and self.use_stopwords:
            try:
                bib.apply_stopwords()
            except Exception:  # noqa: BLE001
                pass
        return bib.df
    
    def _extract_countries_from_affiliations(self, df):
        """Extract countries from affiliations column (like biblium does).
        
        Creates 'Countries of Authors' column if it doesn't exist and 
        'Affiliations' column is present.
        """
        if df is None:
            return df
        
        # Check if Countries column already exists
        country_cols = ["Countries of Authors", "Countries", "Country", "authorships.countries"]
        for col in country_cols:
            if col in df.columns:
                # Already have a countries column
                return df
        
        # Check for Affiliations column
        aff_col = None
        for col in ["Affiliations", "Affiliation", "affiliations", "C1"]:
            if col in df.columns:
                aff_col = col
                break
        
        if aff_col is None:
            return df
        
        # Load country validation data
        valid_countries = set()
        if HAS_BIBLIUM:
            try:
                from biblium import utilsbib
                valid_countries = set(utilsbib._get_l_countries() or [])
            except:
                pass
        
        if not valid_countries:
            # Fallback country list
            valid_countries = set(COUNTRY_CODE_TO_NAME.values())
            # Add some common variations
            valid_countries.update([
                "USA", "UK", "United States", "United Kingdom", "England",
                "Scotland", "Wales", "China", "India", "Germany", "France",
                "Italy", "Spain", "Netherlands", "Belgium", "Switzerland",
                "Sweden", "Norway", "Denmark", "Finland", "Poland", "Russia",
                "Japan", "South Korea", "Australia", "Canada", "Brazil",
                "Mexico", "Argentina", "Chile", "Taiwan", "Hong Kong", 
                "Singapore", "Malaysia", "Thailand", "Indonesia", "Vietnam",
                "Egypt", "South Africa", "Nigeria", "Kenya", "Morocco",
                "Turkey", "Israel", "Saudi Arabia", "Iran", "Pakistan",
                "Ireland", "Austria", "Portugal", "Greece", "Czech Republic",
                "Hungary", "Romania", "Bulgaria", "Croatia", "Slovenia",
                "New Zealand", "Colombia", "Peru", "Venezuela",
            ])
        
        # Extract countries from affiliations
        unique_countries = []
        
        for affil in df[aff_col].fillna(""):
            affil_str = str(affil)
            # Split by semicolon (Scopus style)
            entries = [entry.strip() for entry in affil_str.split(";")]
            # Get last part after comma (usually country)
            countries_raw = [entry.split(",")[-1].strip() for entry in entries if "," in entry]
            # Validate and collect unique countries
            valid = []
            for c in countries_raw:
                # Clean the country name
                c_clean = c.strip().rstrip(".")
                # Check if it's a valid country
                if c_clean in valid_countries:
                    valid.append(c_clean)
                elif c_clean.upper() in COUNTRY_CODE_TO_NAME:
                    valid.append(COUNTRY_CODE_TO_NAME[c_clean.upper()])
            
            unique_list = sorted(set(valid))
            unique_countries.append("; ".join(unique_list))
        
        df = df.copy()
        df["Countries of Authors"] = unique_countries
        
        return df
    
    def _apply_text_processing(self, df):
        """Apply stopwords, synonyms, and extract countries."""
        if df is None:
            return df
        
        # First, extract countries from affiliations if needed
        # standard column names for databases that use other ones (WoS)
        df, _ = bibsources.add_standard_columns(df)
        df = self._extract_countries_from_affiliations(df)
        
        # All keyword-like columns we normalize (author AND index keywords,
        # plus OpenAlex concepts/topics) so synonyms/stopwords apply uniformly.
        kw_candidates = [
            "Author Keywords", "Author keywords", "Keywords", "DE",
            "Index Keywords", "Index keywords", "ID",
            "keywords", "concepts", "topics",
        ]
        kw_cols = [c for c in kw_candidates if c in df.columns]
        if not kw_cols:
            return df

        stopwords = set(self._get_all_stopwords()) if self.use_stopwords else set()

        replacements = {}
        if self.synonyms_text.strip():
            for line in self.synonyms_text.strip().split("\n"):
                if "=" in line:
                    old_t, new_t = line.split("=", 1)
                    if old_t.strip() and new_t.strip():
                        replacements[old_t.strip().lower()] = new_t.strip()

        if not stopwords and not replacements:
            return df

        for kw_col in kw_cols:
            nonnull = df[kw_col].dropna()
            sample = " ".join(str(x) for x in nonnull.iloc[:50])
            # Preserve the column's own separator (each database differs);
            # check space-variants first so "; " wins over ";".
            sep = next((c for c in ["||", "|", "; ", ";", ", "] if c in sample), "; ")

            def _is_stop(phrase):
                pl = phrase.lower().strip()
                if not pl:
                    return True
                if pl in stopwords:
                    return True
                # drop a keyword if ALL of its tokens are stopwords
                toks = [t for t in pl.replace("-", " ").split() if t]
                return bool(toks) and all(t in stopwords for t in toks)

            def process(text, _sep=sep):
                if pd.isna(text):
                    return text
                parts = [p.strip() for p in str(text).split(_sep)]
                if stopwords:
                    parts = [p for p in parts if not _is_stop(p)]
                if replacements:
                    parts = [replacements.get(p.lower(), p) for p in parts]
                return _sep.join(parts)

            df[kw_col] = df[kw_col].apply(process)

        # Also clean Title / Abstract with the SELECTED specific categories,
        # the user's stopword list and the extra stopwords (not the general
        # English list, to keep the text readable).
        if self.use_stopwords:
            cat_words = set()
            for cat in self.selected_categories:
                cat_words.update(w.lower() for w in
                                 self._specific_stopwords.get(cat, []))
            cat_words.update(w.lower() for w in self._user_stopwords)
            if self.extra_stopwords.strip():
                cat_words.update(w.strip().lower()
                                 for w in self.extra_stopwords.split(",") if w.strip())
            cat_words = {w for w in cat_words if w}
            if cat_words:
                singles = {w for w in cat_words if " " not in w}
                multis = sorted((w for w in cat_words if " " in w), key=len, reverse=True)

                def _clean_text(text):
                    if pd.isna(text):
                        return text
                    txt = str(text)
                    for ph in multis:
                        txt = re.sub(r"(?i)\b" + re.escape(ph) + r"\b", " ", txt)
                    if singles:
                        kept = [w for w in txt.split()
                                if re.sub(r"[^\w-]", "", w).lower() not in singles]
                        txt = " ".join(kept)
                    return re.sub(r"\s+", " ", txt).strip()

                for tc in [c for c in ("Title", "Abstract", "title", "abstract")
                           if c in df.columns]:
                    df[tc] = df[tc].apply(_clean_text)

        return df
    
    def _fetch_api(self):
        """Fetch from OpenAlex API."""
        self.Error.clear()
        self.Information.clear()
        
        if not self.api_query.strip():
            self.Error.load_error("Enter a search query")
            return
        
        if not HAS_REQUESTS:
            self.Error.load_error("requests package required")
            return
        
        if self.user_stopwords_file:
            self._load_user_stopwords()
        
        # Cancel any existing worker
        if self._worker and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(1000)
        
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.status_label.setText("Starting fetch...")
        self.fetch_btn.setEnabled(False)
        self.load_btn.setEnabled(False)
        
        # Get doc type safely
        try:
            if isinstance(self.api_doc_type, int) and self.api_doc_type > 0:
                doc_type = DOC_TYPE_OPTIONS[self.api_doc_type]
            else:
                doc_type = None
        except:
            doc_type = None
        
        params = {
            "query": self.api_query,
            "search_type": self.search_by_combo.currentText(),
            "year_from": self.api_year_from,
            "year_to": self.api_year_to,
            "doc_type": doc_type,
            "max_results": self.api_max_results,
            "open_access": self.api_open_access,
            "email": self.api_email,
            "api_key": self.api_key_edit.text(),
            "sort": self.api_sort,
            "sort_secondary": self.api_sort_secondary,
        }
        
        self._worker = FetchWorker(params)
        self._worker.progress.connect(self._on_fetch_progress, Qt.QueuedConnection)
        self._worker.finished.connect(self._on_fetch_finished, Qt.QueuedConnection)
        self._worker.start()
    
    def _on_fetch_progress(self, pct, msg):
        self.progress_bar.setValue(pct)
        self.status_label.setText(msg)
    
    def _on_fetch_finished(self, result, error):
        self.progress_bar.setVisible(False)
        self.fetch_btn.setEnabled(True)
        self.load_btn.setEnabled(True)
        
        if error:
            if error != "Cancelled":
                self.Error.load_error(error)
            self.status_label.setText(f"Error: {error}")
            return
        
        if result is None or (isinstance(result, pd.DataFrame) and result.empty):
            self.Error.empty_data()
            self.status_label.setText("No data found")
            return
        
        # Apply text processing
        result = self._apply_text_processing(result)
        
        self._data = result
        n_rows, n_cols = result.shape
        
        self._send_output()
        self.Outputs.overlap.send(None)
        self.Information.loaded(n_rows, n_cols)
        self.status_label.setText(f"✓ Loaded {n_rows:,} records with {n_cols} columns")
    
    def _send_output(self):
        if self._data is None:
            self.Outputs.data.send(None)
            return
        try:
            table = self._df_to_table(self._data)
            self.Outputs.data.send(table)
        except Exception as e:
            self.Error.load_error(f"Conversion: {e}")
            self.Outputs.data.send(None)
    
    def _df_to_table(self, df):
        """Convert DataFrame to Orange Table."""
        attrs = []
        metas = []
        
        for col in df.columns:
            col_data = df[col]
            if pd.api.types.is_numeric_dtype(col_data.dtype):
                attrs.append(ContinuousVariable(str(col)))
            elif pd.api.types.is_bool_dtype(col_data.dtype):
                attrs.append(DiscreteVariable(str(col), values=["False", "True"]))
            elif col_data.nunique() <= 20 and col_data.nunique() > 0:
                values = [str(v) for v in sorted(col_data.dropna().unique())]
                if values:
                    attrs.append(DiscreteVariable(str(col), values=values))
                else:
                    metas.append(StringVariable(str(col)))
            else:
                metas.append(StringVariable(str(col)))
        
        domain = Domain(attrs, metas=metas)
        
        X = np.zeros((len(df), len(attrs)), dtype=float)
        M = np.zeros((len(df), len(metas)), dtype=object)
        
        for i, var in enumerate(attrs):
            col = df[var.name]
            if isinstance(var, ContinuousVariable):
                X[:, i] = pd.to_numeric(col, errors="coerce").fillna(np.nan).values
            elif isinstance(var, DiscreteVariable):
                mapping = {v: j for j, v in enumerate(var.values)}
                X[:, i] = col.apply(lambda x: mapping.get(str(x), np.nan)).values
        
        for i, var in enumerate(metas):
            M[:, i] = df[var.name].fillna("").astype(str).values
        
        return Table.from_numpy(domain, X, metas=M if metas else None)
    
    def onDeleteWidget(self):
        if self._worker and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(1000)
        super().onDeleteWidget()


if __name__ == "__main__":
    WidgetPreview(OWBibliographicData).run()
