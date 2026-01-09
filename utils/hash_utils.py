import hashlib
from typing import Union

BUCKET_SIZE = 10000

def hash_and_assign_bucket(data:str) -> Union[int,None]:
    try:
        hex_hash = hashlib.sha256(data.encode()).hexdigest()
        hash_as_int = int(hex_hash, 16)
        mapped_bucket = hash_as_int % BUCKET_SIZE
        return mapped_bucket
    except Exception:
        return None