# User guide

## Create an archive

1. Start the backend and frontend using the repository README.
2. Enter a complete public `https://` or `http://` address.
3. Optionally select the maximum pages and crawl depth. The service caps these at 20 pages and depth 3.
4. Choose **Scan first** to review discovered content, or choose **Start conversion**.
5. Wait for the progress indicator. Download the ZIP when the result panel says the archive is ready.
6. Review `conversion-report.json` and `README.txt` inside the ZIP before relying on its contents.

## Manage history

The dashboard lists recent conversions. Open **Conversion history** to see saved page/resource counts, download ready archives, refresh status, or remove a completed conversion.

## Understand the report

The report includes discovered/downloaded page counts, asset counts, failed and skipped resources, archive size, likely internet dependencies and known limitations. A report is informational; it does not verify complete offline operation.

## Archive safely

Only archive websites you are permitted to copy. Saved HTML comes from an untrusted source; scripts are inert in the generated HTML, but review all archive contents and use a safe browser profile when testing unknown websites.
