"""The constants of section 8 of the contract."""

LIMITS = {
    # facets: 2 * count + FA + FS * S + FQ * q + FN * n * (1 + q) + FW * w + FY * y * lg(y + 2)
    "FA": 30_000,
    "FS": 2_000,
    "FQ": 5_000,
    "FN": 100,
    "FW": 100,
    "FY": 80,
    # highlight: HA + HS * S + HT * (t + u + g) + HM * m * c
    "HA": 30_000,
    "HS": 2_000,
    "HT": 400,
    "HM": 4_000,
}
CPU_SECONDS = 60
MEMORY_GROWTH = 1024**3  # how much a process may grow during one call
