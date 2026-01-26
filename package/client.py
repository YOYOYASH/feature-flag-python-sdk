from datetime import datetime, timezone
import json
from typing import Optional
from collections import deque
import httpx
import asyncio
import threading
from utils.hash_utils import hash_and_assign_bucket
from utils.rules_utils import rules_pass, assign_variant


EXPOSURE_BUFFER_LIMIT =  100
BATCH_SIZE_LIMIT = 50
EXPOSURE_SLEEP = 5
BOOTSTRAP_SLEEP = 60


class FeatureFlagClient:
    def __init__(self,api_key,service_url) -> None:
        self.api_key = api_key
        self.service_url = service_url
        self.curr_version = ""
        self.last_updated = datetime.now()
        self._cache = {}
        self._runnig = False
        self._exposure_buffer = deque()
        self._polling_task: Optional[asyncio.Task] = None
        self._exposure_poll_task: Optional[asyncio.Task] = None
    
    async def start(self):
        self._runnig = True
        self._exposure_poll_task = asyncio.get_event_loop().create_task(self.start_exposure_poll())
        self._polling_task = asyncio.get_event_loop().create_task(self.start_config_poll())

    async def stop(self):
        self._runnig = False
        if self._exposure_poll_task:
            self._exposure_poll_task.cancel()
            try:
                await self._exposure_poll_task
            except asyncio.CancelledError:
                pass
        if self._polling_task:
            self._polling_task.cancel()
            try:
                await self._polling_task
            except asyncio.CancelledError:
                pass
        


    def _build_cache(self,flags:list[dict]) -> dict:
        cache = {}
        for flag in flags:
            cache[flag['flag_key']] = flag

        return cache 
    
    async def bootstrap(self):
        url = f"{self.service_url}/sdk/bootstrap?curr_version={self.curr_version}"
        headers = {
            "X-API-KEY": self.api_key
        }

        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(url=url, headers=headers)
                response.raise_for_status()

            data = response.json()

            if data.get("changed") is False:
                return

            _config = data.get("config", [])
            self._cache = self._build_cache(_config)
            self.curr_version = data.get("version", self.curr_version)
            self.last_updated = datetime.now(timezone.utc)
            

        except httpx.HTTPStatusError:
            return
        except httpx.RequestError:
            return

    def is_enabled(self,flag_key:str,user:dict,context:Optional[dict] = None):
        try:
            if not user or not user.get("id"):
                return False
            
            if context is None:
                context = {}


            flag = self._cache.get(flag_key)

            if not flag:
                return False

            if not flag.get("enabled", False):
                return False
            
            if not rules_pass(flag.get('rules',{}),user):
                return False
            
            data_to_hash = f"{flag_key}:{user['id']}"
            user_assigned_bucket = hash_and_assign_bucket(data_to_hash)
            if user_assigned_bucket is None:
                return False

            rollout_percentage = flag.get('rollout_percent',0)

            assigned_variant = assign_variant(user_assigned_bucket,rollout_percentage,flag.get('variant_weights',{}))
            

            if rollout_percentage == 0:
                return False
            enabled = (
                            rollout_percentage == 100 or
                            user_assigned_bucket < rollout_percentage * 100
                        )
            if enabled:
                self.record_exposure(flag_key=flag_key,user_id=user["id"],variant=assigned_variant,context=context,created_at=datetime.now(tz=timezone.utc))
            

            return enabled
        except Exception:
            return False

    def get_variant(self,flag_key:str,user:dict) -> str:
        try:
            if not user or not user.get("id"):
                return ""
            flag = self._cache.get(flag_key)

            if not flag:
                return ""

            if not flag.get("enabled", False):
                return ""
            data_to_hash = f"{flag_key}:{user['id']}"

            user_assigned_bucket = hash_and_assign_bucket(data_to_hash)
            if user_assigned_bucket is None:
                return ""
            
            rollout_percentage = flag.get('rollout_percent',0)

            variant = assign_variant(user_assigned_bucket,rollout_percentage,flag.get('variant_weights',{}))
            return variant


        except Exception:
            return ""
        
    
    def record_exposure(self,flag_key:str,user_id:str,variant:str,context:dict,created_at:datetime):
        try:
            exposure_data = {
                "flag_key": flag_key,
                "user_id":user_id,
                "variant":variant,
                "context":context,
                "created_at":created_at.isoformat()
            }
            if len(self._exposure_buffer) <= EXPOSURE_BUFFER_LIMIT:
                self._exposure_buffer.append(exposure_data)
        except Exception:
            return

    async def start_exposure_poll(self):
        retries = 0
        async with httpx.AsyncClient(timeout=10) as client:
            while self._runnig:
                try:
                    batch = []
                    while self._exposure_buffer and len(batch) < BATCH_SIZE_LIMIT:
                        batch.append(self._exposure_buffer.popleft())


                    if not batch:
                        await asyncio.sleep(EXPOSURE_SLEEP)
                        continue

                    response = await client.post(
                        f"{self.service_url}/sdk/events",
                        headers={"X-API-KEY": self.api_key},
                        json=batch
                    )
                    response.raise_for_status()


                    retries = 0  # reset on success

                except (httpx.RequestError, httpx.HTTPStatusError,Exception) as e:
                    print(e)
                    retries += 1
                    await asyncio.sleep(min(2 ** retries, 30))
    
 

    async def start_config_poll(self):
        try:
            await self.bootstrap()
        except Exception:
            pass
        await asyncio.sleep(BOOTSTRAP_SLEEP)