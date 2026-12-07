def parse_bestprof(file_path):
    """Self-adjusting parser for PRESTO .bestprof files."""
    profile = []
    period_sec = None

    with open(file_path, 'r') as f:
        for line in f:
            # Detect any standard PRESTO period field
            if period_sec is None and any(key in line for key in ['P_topo', 'P_bary', 'Period', 'Best-fit']):
                match = re.search(r'=\s*([\d\.]+)', line)
                if match:
                    raw_val = float(match.group(1))
                    # Automatically convert to seconds if labeled in milliseconds
                    if '(ms)' in line or 'ms' in line.lower():
                        period_sec = raw_val / 1000.0
                    else:
                        period_sec = raw_val

            # Skip comments
            if line.startswith('#'):
                continue

            # Read the intensity values (Column 2)
            parts = line.strip().split()
            if len(parts) >= 2:
                try:
                    profile.append(float(parts[1]))
                except ValueError:
                    continue

    return np.array(profile), period_sec