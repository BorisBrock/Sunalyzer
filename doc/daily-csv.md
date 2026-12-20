# Daily CSV import

Start with a separate, empty data directory and a copy of the configuration
template. Keep the other settings. Set device.start_date to the first day of
operation and use DailyCsv as the device type. Place completed UTF-8 files
ending in .csv in data/import on the host (the import subfolder of the
mounted data directory). The grabber checks for changes at its usual interval.
Move files into place after writing them.

By default the importer accepts Sunalyzer daily exports in kWh.

```csv
date;production;consumption;feed_in
2025-01-01;4.5;5.7;1.1
```

For other exports, including Fox ESS, match the exact header names and
date format to your report. These names are examples.

```yaml
device:
  type: DailyCsv
  start_date: 2025-01-01
daily_csv:
  folder: data/import
  delimiter: ","
  decimal: "."
  date_format: "%d/%m/%Y"
  columns:
    date: Date
    production: Generation (kWh)
    consumption: Load (kWh)
    feed_in: Export (kWh)
```

Use one row per completed local day, with total household consumption
including self-consumption. Exclude summary rows, thousands separators,
instantaneous power, running meter readings and monthly totals. Extra
columns are ignored. Battery systems can affect the dashboard's derived
self-consumption estimates.

The dashboard opens all-time history. No live readings, power records
or minute graphs are available. Identical days count once even in overlapping
reports. A conflict or invalid row rejects the batch. Check data/grabber.log.
Removing a file leaves its imported days intact. To correct a stored day,
rebuild in a fresh directory from corrected reports. Keep your originals
and never switch the CSV database to a live device.
