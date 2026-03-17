# MTS - Multilingual TinyStories Pipelines

This folder contains two production-ready pipelines for the Multilingual TinyStories project.

## Pipelines

### 1. Sarvam-M Prompt Generation Pipeline

**File:** `sarvam_m_prompt_generation.py`

Generates children's stories in Indic languages using Sarvam AI's multilingual model. Uses random prompt generation with configurable story elements.

#### Features
- Parallel story generation with configurable batch size and workers
- Progress tracking with tqdm progress bars
- Resume capability from existing data
- Comprehensive logging with file and console output
- Token counting and statistics
- Story filtering and deduplication

#### Usage

```bash
# Basic usage with API key from environment
export SARVAM_API_KEY="your-api-key"
./sarvam_m_prompt_generation.py

# Generate for specific languages
./sarvam_m_prompt_generation.py --languages ta te kn

# Custom configuration
./sarvam_m_prompt_generation.py \
  --api-key YOUR_KEY \
  --languages gu pa \
  --batch-size 8 \
  --max-workers 8 \
  --output-dir ./output \
  --log-level DEBUG \
  --log-file pipeline.log

# Start fresh without resuming
./sarvam_m_prompt_generation.py --no-resume

# Disable language detection filtering
./sarvam_m_prompt_generation.py --disable-lang-check
```

#### Arguments

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `--api-key` | str | env var | Sarvam API key |
| `--languages` | list | all | Language codes (gu, kn, ml, or, pa, ta, te) |
| `--batch-size` | int | 4 | Stories to generate in parallel |
| `--max-workers` | int | 4 | Maximum parallel workers |
| `--min-tokens` | int | 50 | Minimum tokens per story |
| `--max-tokens` | int | 300 | Maximum tokens per story |
| `--output-dir` | str | data | Output directory |
| `--resume` | flag | True | Resume from existing data |
| `--no-resume` | flag | False | Start fresh |
| `--disable-lang-check` | flag | False | Disable language filtering |
| `--log-level` | str | INFO | DEBUG, INFO, WARNING, ERROR |
| `--log-file` | str | None | Optional log file path |

---

### 2. Translation Scraper Pipeline

**File:** `translation_scraper.py`

Translates stories from source language to target language using Google Translate via Selenium web scraping.

#### Features
- Automated Google Translate scraping with Selenium
- Progress tracking with tqdm progress bars
- Resume capability from checkpoint
- Comprehensive logging and error handling
- Translation statistics and timing
- Headless browser mode support
- Configurable retry logic

#### Usage

```bash
# Basic translation from Gujarati to Konkani
./translation_scraper.py \
  --source-lang gu \
  --target-lang gom \
  --input-file data/stories_gu_final.jsonl

# Headless mode with custom delay
./translation_scraper.py \
  --source-lang gu \
  --target-lang hi \
  --input-file data/stories_gu_final.jsonl \
  --output-dir translated \
  --headless \
  --delay 2.0 \
  --max-retries 5 \
  --log-level DEBUG \
  --log-file translation.log
```

#### Arguments

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `--source-lang` | str | **required** | Source language code |
| `--target-lang` | str | **required** | Target language code |
| `--input-file` | str | **required** | Input JSONL file path |
| `--output-dir` | str | translated_data | Output directory |
| `--headless` | flag | False | Run browser without UI |
| `--delay` | float | 1.5 | Delay between translations (seconds) |
| `--max-retries` | int | 3 | Maximum retry attempts |
| `--log-level` | str | INFO | DEBUG, INFO, WARNING, ERROR |
| `--log-file` | str | None | Optional log file path |

#### Requirements

The translation scraper requires Chrome and ChromeDriver to be installed:

```bash
# Install Chrome (if not already installed)
# For Fedora/RHEL:
sudo dnf install google-chrome-stable

# ChromeDriver is typically installed automatically by selenium
# If needed, install manually from: https://chromedriver.chromium.org/
```

---

## Output Structure

### Sarvam-M Pipeline Output
```
data/
├── stories_gu.jsonl      # Generated stories
├── stories_ta.jsonl
└── stats.json            # Generation statistics
```

### Translation Pipeline Output
```
translated_data/
├── stories_gom.jsonl     # Translated stories
├── stats_gom.json        # Translation statistics
└── ...
```

## Examples

### Example 1: Generate Tamil stories with custom settings
```bash
./sarvam_m_prompt_generation.py \
  --languages ta \
  --batch-size 10 \
  --max-workers 10 \
  --log-file logs/tamil_generation.log
```

### Example 2: Translate to multiple languages
```bash
# Gujarati to Konkani
./translation_scraper.py \
  --source-lang gu \
  --target-lang gom \
  --input-file data/stories_gu_final.jsonl \
  --headless

# Gujarati to Hindi
./translation_scraper.py \
  --source-lang gu \
  --target-lang hi \
  --input-file data/stories_gu_final.jsonl \
  --headless
```

### Example 3: Debug mode with detailed logging
```bash
./sarvam_m_prompt_generation.py \
  --languages te \
  --log-level DEBUG \
  --log-file debug_output.log \
  --batch-size 2
```

## Interruption Handling

Both pipelines support graceful interruption:

- Press `Ctrl+C` to stop the pipeline
- Progress is automatically saved
- Resume by running the same command again
- Use `--no-resume` to start fresh

## Logging

Logs include:
- Timestamp and log level
- Progress updates
- Error messages with stack traces
- Statistics and performance metrics

Enable file logging for production runs:
```bash
--log-file logs/pipeline_$(date +%Y%m%d_%H%M%S).log
```

## Dependencies

Both pipelines require the parent project's dependencies:
- `config.py` - Configuration constants
- `modules/` - Core pipeline modules

Translation scraper additional requirements:
- `selenium` - Web automation
- Chrome browser and ChromeDriver

## Notes

- The Sarvam-M pipeline uses modules from the parent directory
- Both scripts use `sys.path.insert(0, ...)` to access parent modules
- Statistics are saved after each story/translation for resumption
- Exit codes: 0 (success), 1 (error), 130 (keyboard interrupt)

## Citation

```bibtex
@dataset{multilingual_tinystories_2026,
  title={Multilingual TinyStories: A Synthetic Combinatorial Corpus of Indic Children's Stories for Training Small Language Models},
  author={Deepon Halder, Angira Mukherjee},
  year={2026},
  howpublished={\\url{https://huggingface.co/datasets/deeponh/multilingual-tinystories}}
}
```