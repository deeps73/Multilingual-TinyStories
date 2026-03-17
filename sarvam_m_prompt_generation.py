#!/usr/bin/env python3
"""
Sarvam-M Prompt Generation Pipeline

Generates children's stories in Indic languages using Sarvam AI models.
Uses random prompt generation with configurable characters, settings, objects, and themes.
"""

import os
import sys
import time
import json
import logging
import argparse
from pathlib import Path
from typing import Optional, List, Dict, Any
from tqdm import tqdm

sys.path.insert(0, str(Path(__file__).parent.parent))

from config import (
    LANGUAGES,
    SARVAM_MODEL,
    GENERATION_CONFIG,
    BATCH_SIZE,
    MAX_WORKERS,
    MAX_REQUESTS_PER_MINUTE,
    MIN_STORY_TOKENS,
    MAX_STORY_TOKENS,
    OUTPUT_DIR,
    ENV_VAR_API_KEY,
)
from modules.prompt_generator import generate_random_prompt, GeneratedPrompt
from modules.story_generator import StoryGenerator, GeneratedStory
from modules.filtering import StoryFilter, FilteredStory
from modules.token_counter import TokenCounter
from modules.dataset_saver import DatasetSaver


def setup_logging(log_level: str = "INFO", log_file: Optional[str] = None) -> logging.Logger:
    """Setup logging configuration with file and console handlers."""
    logger = logging.getLogger("sarvam_pipeline")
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


class SarvamMPipeline:
    """Pipeline for generating stories using Sarvam-M model."""
    
    def __init__(
        self,
        api_key: str,
        languages: Optional[List[str]] = None,
        batch_size: int = BATCH_SIZE,
        max_workers: int = MAX_WORKERS,
        min_tokens: int = MIN_STORY_TOKENS,
        max_tokens: int = MAX_STORY_TOKENS,
        enable_lang_check: bool = True,
        output_dir: str = OUTPUT_DIR,
        resume: bool = True,
        logger: Optional[logging.Logger] = None,
    ):
        """Initialize the Sarvam-M pipeline.
        
        Args:
            api_key: Sarvam API key
            languages: List of language codes to generate stories for
            batch_size: Number of stories to generate in parallel
            max_workers: Maximum number of parallel workers
            min_tokens: Minimum tokens per story
            max_tokens: Maximum tokens per story
            enable_lang_check: Enable language detection filtering
            output_dir: Directory to save output files
            resume: Resume from existing data
            logger: Logger instance
        """
        self.logger = logger or logging.getLogger(__name__)
        self.api_key = api_key
        self.languages = languages or list(LANGUAGES.keys())
        self.batch_size = batch_size
        self.max_workers = max_workers

        self.logger.info(
            f"Initializing Sarvam-M pipeline (rate limit: {MAX_REQUESTS_PER_MINUTE} req/min)"
        )
        
        self.generator = StoryGenerator(
            api_key=api_key, max_requests_per_minute=MAX_REQUESTS_PER_MINUTE
        )
        self.token_counter = TokenCounter()
        self.filter = StoryFilter(
            api_key=api_key,
            min_tokens=min_tokens,
            max_tokens=max_tokens,
            enable_lang_check=enable_lang_check,
        )
        self.saver = DatasetSaver(output_dir=output_dir, flush_every=1, resume=resume)

        if resume:
            all_existing_texts = []
            for lang in self.languages:
                existing = self.saver.language_data.get(lang, [])
                texts = [e["text"] for e in existing]
                all_existing_texts.extend(texts)
            if all_existing_texts:
                self.logger.info(
                    f"Loading {len(all_existing_texts)} existing stories into deduplicator"
                )
                self.filter.deduplicator.load_existing_texts(all_existing_texts)

        for lang in self.languages:
            existing_tokens = self.saver.language_stats[lang]["total_tokens"]
            existing_stories = self.saver.language_stats[lang]["total_stories"]
            self.logger.info(
                f"{lang}: {existing_stories} stories, {existing_tokens:,} tokens already present"
            )

        self.stats = {
            "languages": {},
            "start_time": None,
            "end_time": None,
        }

    def generate_for_language(
        self, language: str, target_tokens: int
    ) -> Dict[str, Any]:
        """Generate stories for a specific language until target tokens reached.
        
        Args:
            language: Language code
            target_tokens: Target number of tokens to generate
            
        Returns:
            Dictionary with generation statistics
        """
        lang_config = LANGUAGES.get(language)
        lang_name = lang_config.name if lang_config else language.upper()

        existing_tokens = self.saver.language_stats[language]["total_tokens"]
        remaining_tokens = max(0, target_tokens - existing_tokens)

        self.logger.info(f"Generating stories for {lang_name} ({language})")
        self.logger.info(
            f"Target: {target_tokens:,} tokens, Already: {existing_tokens:,}, Remaining: {remaining_tokens:,}"
        )

        current_tokens = existing_tokens
        batch_num = 0
        stories_generated = 0
        stories_filtered = 0

        pbar = tqdm(
            total=target_tokens,
            initial=existing_tokens,
            desc=f"{lang_name}",
            unit="tokens",
            unit_scale=True,
        )

        try:
            while current_tokens < target_tokens:
                prompts = [generate_random_prompt(language) for _ in range(self.batch_size)]

                stories = self.generator.generate_parallel(
                    prompts, max_workers=self.max_workers
                )

                all_texts = [s.text if s.text else "" for s in stories]
                token_counts = self.token_counter.count_tokens_batch(all_texts)

                filtered_stories = []
                for story, tokens in zip(stories, token_counts):
                    filtered = FilteredStory(
                        text=story.text if story.text else "",
                        language=story.language,
                        tokens=tokens,
                        detected_language=None,
                        detected_script=None,
                        is_valid=True,
                        filter_reason=None
                    )
                    filtered_stories.append(filtered)
                    current_tokens += tokens

                self.saver.add_stories(filtered_stories)

                batch_num += 1
                stories_generated += len(stories)
                stories_filtered += sum(1 for f in filtered_stories if not f.is_valid)

                pbar.n = current_tokens
                pbar.refresh()

                if batch_num % 10 == 0:
                    success_rate = (
                        (stories_generated - stories_filtered) / stories_generated * 100
                    )
                    self.logger.info(
                        f"Batch {batch_num}: {current_tokens:,}/{target_tokens:,} tokens "
                        f"({success_rate:.1f}% success rate)"
                    )

                time.sleep(0.5)

        except KeyboardInterrupt:
            self.logger.warning("Generation interrupted by user")
            raise
        finally:
            pbar.close()

        lang_stats = self.saver.get_current_counts()

        return {
            "language": language,
            "target_tokens": target_tokens,
            "generated_tokens": current_tokens,
            "total_stories": lang_stats.get(language, 0),
            "batches": batch_num,
        }

    def run(self) -> Dict[str, Any]:
        """Run the pipeline for all configured languages.
        
        Returns:
            Dictionary with overall statistics
        """
        self.stats["start_time"] = time.time()

        self.logger.info(
            f"Starting story generation for {len(self.languages)} languages"
        )
        
        if self.languages:
            lang_config = LANGUAGES.get(self.languages[0])
            if lang_config:
                self.logger.info(f"Target per language: {lang_config.target_tokens:,} tokens")

        results = {}

        for lang in self.languages:
            lang_config = LANGUAGES.get(lang)
            if not lang_config:
                self.logger.warning(f"Unknown language: {lang}")
                continue

            try:
                result = self.generate_for_language(lang, lang_config.target_tokens)
                results[lang] = result

                self.logger.info(f"Completed {lang}: {result['total_stories']} stories")

            except KeyboardInterrupt:
                self.logger.warning("Interrupted by user")
                break
            except Exception as e:
                self.logger.error(f"Error generating for {lang}: {e}", exc_info=True)
                continue

        final_stats = self.saver.final_save()

        self.stats["end_time"] = time.time()
        self.stats["total_time"] = self.stats["end_time"] - self.stats["start_time"]
        self.stats["results"] = results
        self.stats["final"] = json.loads(json.dumps(final_stats))

        self._print_summary()

        return self.stats

    def _print_summary(self):
        """Print a summary of generation results."""
        print("\n" + "=" * 60)
        print("SARVAM-M STORY GENERATION COMPLETE")
        print("=" * 60)

        for lang, result in self.stats.get("results", {}).items():
            lang_cfg = LANGUAGES.get(lang)
            lang_name = lang_cfg.name if lang_cfg else lang.upper()
            print(f"\n{lang_name} ({lang}):")
            print(f"  Stories generated: {result.get('total_stories', 0):,}")
            print(f"  Tokens: {result.get('generated_tokens', 0):,}")
            print(f"  Batches: {result.get('batches', 0)}")

        total_time = self.stats.get("total_time", 0)
        print(f"\nTotal time: {total_time / 3600:.2f} hours")
        print("=" * 60)


def main():
    """Main entry point for the Sarvam-M pipeline."""
    parser = argparse.ArgumentParser(
        description="Sarvam-M Prompt Generation Pipeline for Indic Language Stories",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    
    parser.add_argument(
        "--api-key",
        type=str,
        help=f"Sarvam API key (or set {ENV_VAR_API_KEY} environment variable)",
    )
    parser.add_argument(
        "--languages",
        nargs="+",
        choices=list(LANGUAGES.keys()),
        help="Languages to generate stories for",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=BATCH_SIZE,
        help="Number of stories to generate in parallel",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=MAX_WORKERS,
        help="Maximum number of parallel workers",
    )
    parser.add_argument(
        "--min-tokens",
        type=int,
        default=MIN_STORY_TOKENS,
        help="Minimum tokens per story",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=MAX_STORY_TOKENS,
        help="Maximum tokens per story",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=OUTPUT_DIR,
        help="Output directory for generated stories",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        default=True,
        help="Resume from existing data",
    )
    parser.add_argument(
        "--no-resume",
        action="store_true",
        help="Start fresh without resuming",
    )
    parser.add_argument(
        "--disable-lang-check",
        action="store_true",
        help="Disable language detection filtering",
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

    api_key = args.api_key or os.getenv(ENV_VAR_API_KEY)
    if not api_key:
        logger.error(f"API key required. Set {ENV_VAR_API_KEY} or pass --api-key")
        sys.exit(1)

    languages = args.languages or list(LANGUAGES.keys())
    resume = not args.no_resume
    enable_lang_check = not args.disable_lang_check

    logger.info("=" * 60)
    logger.info("Sarvam-M Prompt Generation Pipeline")
    logger.info("=" * 60)
    logger.info(f"Languages: {', '.join(languages)}")
    logger.info(f"Batch size: {args.batch_size}")
    logger.info(f"Max workers: {args.max_workers}")
    logger.info(f"Output directory: {args.output_dir}")
    logger.info(f"Resume: {resume}")
    logger.info(f"Language check: {enable_lang_check}")
    logger.info("=" * 60)

    try:
        pipeline = SarvamMPipeline(
            api_key=api_key,
            languages=languages,
            batch_size=args.batch_size,
            max_workers=args.max_workers,
            min_tokens=args.min_tokens,
            max_tokens=args.max_tokens,
            enable_lang_check=enable_lang_check,
            output_dir=args.output_dir,
            resume=resume,
            logger=logger,
        )

        results = pipeline.run()

        logger.info(f"Final statistics saved to {args.output_dir}")
        sys.exit(0)

    except KeyboardInterrupt:
        logger.warning("\nPipeline interrupted by user. Progress has been saved.")
        sys.exit(130)
    except Exception as e:
        logger.error(f"Pipeline failed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
