# Data source

**SECOM dataset.** McCann, M. & Johnston, A. (2008). *SECOM* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C54305

- Licence: CC BY 4.0
- Content: real sensor and process measurements from a semiconductor manufacturing line, July to October 2008
  - 1,567 production units, 590 anonymised sensor signals
  - Pass/fail result from in-house line testing, with a time stamp
- Files:
  - `secom.data`: space-separated, `NaN` for missing values, no header
  - `secom_labels.data`: `-1` = pass, `1` = fail, and a time stamp `"dd/mm/yyyy hh:mm:ss"`
  - `secom.names`: the original description

The sensor names are anonymised. Nothing in this project assigns physical meaning (temperature, pressure and so on) to any signal.

SHA-256 of the files used:

```
20f0e7ee434f7dcbae0eea9ffff009a2b57f42d6b0dc9a5bd4f00782c0a3374c  secom.data
126884cf453705c9e61a903fe906f0665a3b45ce3639e621edc5c93c89627e03  secom_labels.data
```

To refresh the files, download them from https://archive.ics.uci.edu/dataset/179/secom into this folder.
