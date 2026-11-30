def next_id(prefix: str, existing: list) -> str:
    nums = []
    for e in existing:
        if isinstance(e, str) and e.startswith(prefix):
            try:
                nums.append(int(e[len(prefix):]))
            except ValueError:
                pass
    n = max(nums) + 1 if nums else 1
    return f'{prefix}{n:03d}'
