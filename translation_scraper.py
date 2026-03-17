#!/usr/bin/env python3
"""
Translation Scraper Pipeline

Translates stories from source language to target language using Google Translate via Selenium.
Supports batch processing with progress tracking, resumption, and detailed statistics.
"""

import json
import time
import sys
import logging
import argparse
from pathlib import Path
from typing import Dict, Optional, List
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from tqdm import tqdm


def setup_logging(log_level: str = "INFO", log_file: Optional[str] = None) -> logging.Logger:
    """Setup logging configuration with file and console handlers.
    
    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR)
        log_file: Optional path to log file
        
    Returns:
        Configured logger instance
    """
    logger = logging.getLogger("translation_scraper")
    logger.setLevel(getattr(logging, log_level.upper()))
    
    log_format = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    formatter = logging.Formatter(log_format)
    
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(getattr(logging, log_level.upper()))
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    
    if log_file:
        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
        logger.info(f"Logging to file: {log_file}")
    
    return logger


class GoogleTranslateScraper:
    """Scraper for Google Translate using Selenium WebDriver."""

    BASE_URL_TEMPLATE = "https://translate.google.co.in/?sl={source_lang}&tl={target_lang}&text=%0A&op=translate"

    def __init__(
        self,
        source_lang: str,
        target_lang: str,
        headless: bool = False,
        logger: Optional[logging.Logger] = None,
    ):
        """Initialize the scraper with Chrome driver.

        Args:
            source_lang: Source language code (e.g., 'gu', 'en')
            target_lang: Target language code (e.g., 'gom', 'hi')
            headless: Run browser in headless mode (no UI)
            logger: Logger instance
        """
        self.source_lang = source_lang
        self.target_lang = target_lang
        self.headless = headless
        self.logger = logger or logging.getLogger(__name__)
        self.driver = None
        self._setup_driver()

    def _setup_driver(self):
        """Setup Chrome WebDriver with appropriate options."""
        self.logger.info("Setting up Chrome WebDriver")
        chrome_options = Options()
        
        if self.headless:
            chrome_options.add_argument('--headless')
            self.logger.info("Running in headless mode")
        
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--disable-blink-features=AutomationControlled')
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)

        self.driver = webdriver.Chrome(options=chrome_options)
        self.driver.implicitly_wait(10)
        self.logger.info("Chrome WebDriver initialized successfully")

    def open_translate_page(self):
        """Open the Google Translate page with preset source and target languages."""
        url = self.BASE_URL_TEMPLATE.format(
            source_lang=self.source_lang,
            target_lang=self.target_lang
        )
        self.logger.debug(f"Opening Google Translate: {url}")
        self.driver.get(url)
        time.sleep(5)

    def translate_text(self, text: str, max_retries: int = 3) -> Optional[str]:
        """Translate text from source to target language.
        
        Args:
            text: Text to translate
            max_retries: Maximum number of retry attempts
            
        Returns:
            Translated text or None if translation fails
        """
        for attempt in range(max_retries):
            try:
                source_textarea = WebDriverWait(self.driver, 10).until(
                    EC.presence_of_element_located((
                        By.CSS_SELECTOR,
                        'textarea[aria-label="Source text"]'
                    ))
                )

                source_textarea.clear()
                time.sleep(0.5)
                source_textarea.send_keys(text)

                time.sleep(7)

                translation_container = WebDriverWait(self.driver, 15).until(
                    EC.presence_of_element_located((
                        By.CSS_SELECTOR,
                        f'span[lang="{self.target_lang}"]'
                    ))
                )

                translation_spans = translation_container.find_elements(
                    By.CSS_SELECTOR,
                    'span.ryNqvb'
                )

                if translation_spans:
                    translated_text = ' '.join(
                        span.text for span in translation_spans if span.text
                    )
                    if translated_text:
                        return translated_text

                alternative_spans = self.driver.find_elements(
                    By.CSS_SELECTOR,
                    f'span.HwtZe[lang="{self.target_lang}"] span.ryNqvb'
                )

                if alternative_spans:
                    translated_text = ' '.join(
                        span.text for span in alternative_spans if span.text
                    )
                    if translated_text:
                        return translated_text

                self.logger.warning(
                    f"No translation text found (attempt {attempt + 1}/{max_retries})"
                )
                time.sleep(2)

            except TimeoutException:
                self.logger.warning(
                    f"Timeout waiting for translation (attempt {attempt + 1}/{max_retries})"
                )
                if attempt < max_retries - 1:
                    time.sleep(2)
            except NoSuchElementException as e:
                self.logger.warning(
                    f"Element not found: {e} (attempt {attempt + 1}/{max_retries})"
                )
                if attempt < max_retries - 1:
                    time.sleep(2)
            except Exception as e:
                self.logger.error(
                    f"Error during translation: {e} (attempt {attempt + 1}/{max_retries})",
                    exc_info=True
                )
                if attempt < max_retries - 1:
                    time.sleep(2)

        return None

    def close(self):
        """Close the WebDriver."""
        if self.driver:
            self.logger.info("Closing WebDriver")
            self.driver.quit()

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()


class TranslationPipeline:
    """Pipeline for translating stories from source to target language."""
    
    def __init__(
        self,
        source_lang: str,
        target_lang: str,
        input_file: Path,
        output_dir: Path,
        headless: bool = False,
        delay: float = 1.5,
        max_retries: int = 3,
        logger: Optional[logging.Logger] = None,
    ):
        """Initialize the translation pipeline.
        
        Args:
            source_lang: Source language code
            target_lang: Target language code
            input_file: Path to input JSONL file
            output_dir: Directory for output files
            headless: Run browser in headless mode
            delay: Delay between translations in seconds
            max_retries: Maximum retry attempts per translation
            logger: Logger instance
        """
        self.source_lang = source_lang
        self.target_lang = target_lang
        self.input_file = input_file
        self.output_dir = output_dir
        self.headless = headless
        self.delay = delay
        self.max_retries = max_retries
        self.logger = logger or logging.getLogger(__name__)
        
        self.output_file = output_dir / f"stories_{target_lang}.jsonl"
        self.stats_file = output_dir / f"stats_{target_lang}.json"
        
        self.output_dir.mkdir(exist_ok=True)

    def load_stories(self) -> List[Dict]:
        """Load stories from input JSONL file.
        
        Returns:
            List of story dictionaries
        """
        self.logger.info(f"Loading stories from {self.input_file}")
        stories = []
        with open(self.input_file, 'r', encoding='utf-8') as f:
            for line in f:
                if line.strip():
                    stories.append(json.loads(line))
        self.logger.info(f"Loaded {len(stories)} stories")
        return stories

    def save_story(self, story: Dict):
        """Save a single translated story to JSONL file.
        
        Args:
            story: Story dictionary to save
        """
        with open(self.output_file, 'a', encoding='utf-8') as f:
            f.write(json.dumps(story, ensure_ascii=False) + '\n')

    def get_progress(self) -> int:
        """Get the number of already translated stories.
        
        Returns:
            Number of completed translations
        """
        if not self.output_file.exists():
            return 0

        count = 0
        with open(self.output_file, 'r', encoding='utf-8') as f:
            for line in f:
                if line.strip():
                    count += 1
        return count

    def load_stats(self) -> Dict:
        """Load translation statistics from JSON file.
        
        Returns:
            Statistics dictionary
        """
        if not self.stats_file.exists():
            return {
                'total_stories': 0,
                'translated': 0,
                'failed': 0,
                'source_lang': self.source_lang,
                'target_lang': self.target_lang,
                'start_time': None,
                'last_update': None,
                'avg_time_per_story': 0
            }

        with open(self.stats_file, 'r', encoding='utf-8') as f:
            return json.load(f)

    def save_stats(self, stats: Dict):
        """Save translation statistics to JSON file.
        
        Args:
            stats: Statistics dictionary to save
        """
        stats['last_update'] = datetime.now().isoformat()
        with open(self.stats_file, 'w', encoding='utf-8') as f:
            json.dump(stats, f, indent=2, ensure_ascii=False)

    def update_stats(self, stats: Dict, success: bool, elapsed_time: float = 0):
        """Update statistics after a translation.
        
        Args:
            stats: Statistics dictionary to update
            success: Whether translation was successful
            elapsed_time: Time taken for translation
        """
        if success:
            stats['translated'] += 1
        else:
            stats['failed'] += 1

        if elapsed_time > 0:
            total_completed = stats['translated'] + stats['failed']
            if total_completed > 0:
                if stats['avg_time_per_story'] == 0:
                    stats['avg_time_per_story'] = elapsed_time
                else:
                    stats['avg_time_per_story'] = (
                        (stats['avg_time_per_story'] * (total_completed - 1) + elapsed_time)
                        / total_completed
                    )

    def run(self):
        """Run the translation pipeline."""
        if not self.input_file.exists():
            self.logger.error(f"Input file {self.input_file} not found")
            sys.exit(1)

        stories = self.load_stories()
        stats = self.load_stats()
        
        if stats['start_time'] is None:
            stats['start_time'] = datetime.now().isoformat()
            stats['total_stories'] = len(stories)

        already_done = self.get_progress()
        if already_done > 0:
            self.logger.info(f"Found {already_done} already translated stories, resuming")
            stories_to_process = stories[already_done:]
        else:
            stories_to_process = stories

        if not stories_to_process:
            self.logger.info("All stories already translated")
            self._print_summary(stats)
            return

        self.logger.info(f"Translating {len(stories_to_process)} stories")
        self.logger.info(f"{self.source_lang} -> {self.target_lang}")
        self.logger.info(f"Output directory: {self.output_dir}")

        with GoogleTranslateScraper(
            source_lang=self.source_lang,
            target_lang=self.target_lang,
            headless=self.headless,
            logger=self.logger
        ) as scraper:
            scraper.open_translate_page()

            for i, story in enumerate(tqdm(stories_to_process, desc="Translating", unit="story")):
                source_text = story.get('text', '')
                
                if not source_text:
                    self.logger.warning(f"Empty text in story {already_done + i + 1}, skipping")
                    continue

                start_time = time.time()
                translated_text = scraper.translate_text(source_text, max_retries=self.max_retries)
                elapsed_time = time.time() - start_time

                if translated_text:
                    translated_story = {
                        'lang': self.target_lang,
                        'text': translated_text,
                        'source_lang': self.source_lang
                    }
                    self.save_story(translated_story)
                    self.update_stats(stats, success=True, elapsed_time=elapsed_time)
                else:
                    self.logger.error(f"Failed to translate story {already_done + i + 1}")
                    translated_story = {
                        'lang': self.target_lang,
                        'text': '',
                        'source_lang': self.source_lang,
                        'error': 'translation_failed'
                    }
                    self.save_story(translated_story)
                    self.update_stats(stats, success=False, elapsed_time=elapsed_time)

                self.save_stats(stats)
                time.sleep(self.delay)

        self.logger.info("Translation complete")
        self._print_summary(stats)

    def _print_summary(self, stats: Dict):
        """Print translation summary.
        
        Args:
            stats: Statistics dictionary
        """
        print("\n" + "=" * 60)
        print("TRANSLATION SUMMARY")
        print("=" * 60)
        print(f"Source language: {stats['source_lang']}")
        print(f"Target language: {stats['target_lang']}")
        print(f"Total stories: {stats['total_stories']}")
        print(f"Translated: {stats['translated']}")
        print(f"Failed: {stats['failed']}")
        if stats['total_stories'] > 0:
            success_rate = stats['translated'] / stats['total_stories'] * 100
            print(f"Success rate: {success_rate:.1f}%")
        print(f"Avg time per story: {stats['avg_time_per_story']:.2f}s")
        print(f"\nOutput files:")
        print(f"  Stories: {self.output_file}")
        print(f"  Statistics: {self.stats_file}")
        print("=" * 60)


def main():
    """Main entry point for the translation scraper pipeline."""
    parser = argparse.ArgumentParser(
        description="Translation Scraper Pipeline using Google Translate",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    
    parser.add_argument(
        "--source-lang",
        type=str,
        required=True,
        help="Source language code (e.g., 'gu', 'en')",
    )
    parser.add_argument(
        "--target-lang",
        type=str,
        required=True,
        help="Target language code (e.g., 'gom', 'hi')",
    )
    parser.add_argument(
        "--input-file",
        type=str,
        required=True,
        help="Path to input JSONL file with stories",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="translated_data",
        help="Output directory for translated stories",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run browser in headless mode (no UI)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.5,
        help="Delay between translations in seconds",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=3,
        help="Maximum retry attempts per translation",
    )
    parser.add_argument(
        "--log-level",
        type=str,
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging level",
    )
    parser.add_argument(
        "--log-file",
        type=str,
        help="Optional log file path",
    )

    args = parser.parse_args()

    logger = setup_logging(log_level=args.log_level, log_file=args.log_file)

    logger.info("=" * 60)
    logger.info("Translation Scraper Pipeline")
    logger.info("=" * 60)
    logger.info(f"Source language: {args.source_lang}")
    logger.info(f"Target language: {args.target_lang}")
    logger.info(f"Input file: {args.input_file}")
    logger.info(f"Output directory: {args.output_dir}")
    logger.info(f"Headless mode: {args.headless}")
    logger.info(f"Delay: {args.delay}s")
    logger.info(f"Max retries: {args.max_retries}")
    logger.info("=" * 60)

    try:
        pipeline = TranslationPipeline(
            source_lang=args.source_lang,
            target_lang=args.target_lang,
            input_file=Path(args.input_file),
            output_dir=Path(args.output_dir),
            headless=args.headless,
            delay=args.delay,
            max_retries=args.max_retries,
            logger=logger,
        )

        pipeline.run()
        sys.exit(0)

    except KeyboardInterrupt:
        logger.warning("\nTranslation interrupted by user. Progress has been saved.")
        sys.exit(130)
    except Exception as e:
        logger.error(f"Pipeline failed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
