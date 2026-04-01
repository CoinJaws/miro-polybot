"""
Weather forecast collector using wttr.in (free, no API key).
Fetches temperature forecasts for cities that have Polymarket weather markets.
"""
import aiohttp
import asyncio
import re
from typing import Optional


# Cities commonly featured on Polymarket weather markets
WEATHER_CITIES = {
    "london": "London",
    "new york": "New+York",
    "nyc": "New+York",
    "toronto": "Toronto",
    "seoul": "Seoul",
    "tokyo": "Tokyo",
    "paris": "Paris",
    "sydney": "Sydney",
    "munich": "Munich",
    "berlin": "Berlin",
    "los angeles": "Los+Angeles",
    "chicago": "Chicago",
    "miami": "Miami",
    "milan": "Milan",
    "beijing": "Beijing",
    "shanghai": "Shanghai",
    "moscow": "Moscow",
    "rome": "Rome",
    "madrid": "Madrid",
    "bangkok": "Bangkok",
    "dubai": "Dubai",
    "singapore": "Singapore",
    "hong kong": "Hong+Kong",
    "amsterdam": "Amsterdam",
    "vienna": "Vienna",
    "warsaw": "Warsaw",
    "istanbul": "Istanbul",
    "cairo": "Cairo",
    "delhi": "Delhi",
    "mumbai": "Mumbai",
    "sao paulo": "Sao+Paulo",
    "mexico city": "Mexico+City",
    "buenos aires": "Buenos+Aires",
    "johannesburg": "Johannesburg",
    "nairobi": "Nairobi",
    "lagos": "Lagos",
    "denver": "Denver",
    "boston": "Boston",
    "phoenix": "Phoenix",
    "seattle": "Seattle",
    "dallas": "Dallas",
    "houston": "Houston",
    "atlanta": "Atlanta",
    "san francisco": "San+Francisco",
    "washington": "Washington",
    "philadelphia": "Philadelphia",
    "minneapolis": "Minneapolis",
    "detroit": "Detroit",
}


class WeatherCollector:
    def __init__(self):
        self._session: Optional[aiohttp.ClientSession] = None
        self._cache: dict = {}

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession()
        return self._session

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()

    async def get_forecast(self, city: str) -> Optional[dict]:
        """Get weather forecast for a city. Returns temp range, conditions."""
        # Normalize city name
        city_key = city.lower().strip()
        city_query = None
        for key, val in WEATHER_CITIES.items():
            if key in city_key:
                city_query = val
                break
        if not city_query:
            city_query = city.replace(" ", "+")

        # Check cache (5 min TTL)
        import time
        cache_key = city_query
        if cache_key in self._cache:
            data, ts = self._cache[cache_key]
            if time.time() - ts < 300:
                return data

        session = await self._get_session()
        try:
            # wttr.in JSON format
            url = f"https://wttr.in/{city_query}?format=j1"
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()

            # Parse forecast
            current = data.get("current_condition", [{}])[0]
            forecast_days = data.get("weather", [])

            result = {
                "city": city,
                "current_temp_c": int(current.get("temp_C", 0)),
                "current_feels_c": int(current.get("FeelsLikeC", 0)),
                "current_humidity": int(current.get("humidity", 0)),
                "forecasts": [],
            }

            for day in forecast_days[:3]:
                hourly = day.get("hourly", [])
                temps = [int(h.get("tempC", 0)) for h in hourly]
                result["forecasts"].append({
                    "date": day.get("date", ""),
                    "max_c": int(day.get("maxtempC", 0)),
                    "min_c": int(day.get("mintempC", 0)),
                    "avg_c": round(sum(temps) / len(temps)) if temps else 0,
                    "hourly_temps": temps,
                })

            self._cache[cache_key] = (result, time.time())
            return result

        except Exception as e:
            print(f"[Weather] Error fetching {city}: {e}")
            return None

    def estimate_temp_probability(self, forecast: dict, target_temp: int,
                                   comparison: str = "exact",
                                   target_date_idx: int = 0) -> float:
        """
        Estimate probability of temperature condition based on forecast.
        comparison: "exact", "above", "below", "high", "low"
        Returns probability 0.0 to 1.0

        Uses Gaussian model: forecast high/low has ~2-3C error for day 0-1,
        ~4-5C error for day 2+. This creates a smooth probability curve.
        """
        import math

        if not forecast or not forecast.get("forecasts"):
            return 0.5

        day = forecast["forecasts"][min(target_date_idx, len(forecast["forecasts"])-1)]
        hourly = day.get("hourly_temps", [])
        max_t = day["max_c"]
        min_t = day["min_c"]

        # Forecast error increases with distance
        # Day 0: ~1.5C error, Day 1: ~2.5C, Day 2: ~4C
        forecast_error = 1.5 + target_date_idx * 1.25

        def _normal_cdf(x, mu, sigma):
            """P(X <= x) for normal distribution."""
            return 0.5 * (1 + math.erf((x - mu) / (sigma * math.sqrt(2))))

        if comparison == "high":
            # "Will highest temp be exactly X°C?"
            # Gaussian around forecast max, with forecast_error as std dev
            # P(high == X) ≈ P(X-0.5 < high < X+0.5)
            p = _normal_cdf(target_temp + 0.5, max_t, forecast_error) - \
                _normal_cdf(target_temp - 0.5, max_t, forecast_error)
            return max(0.02, min(0.50, p))

        elif comparison == "low":
            # Same logic but centered on forecast min
            p = _normal_cdf(target_temp + 0.5, min_t, forecast_error) - \
                _normal_cdf(target_temp - 0.5, min_t, forecast_error)
            return max(0.02, min(0.50, p))

        elif comparison == "above":
            # P(actual high >= target) = P(high > target)
            # = 1 - CDF(target) centered on max_t
            p = 1.0 - _normal_cdf(target_temp, max_t, forecast_error)
            return max(0.02, min(0.98, p))

        elif comparison == "below":
            # P(actual high <= target)
            p = _normal_cdf(target_temp, max_t, forecast_error)
            return max(0.02, min(0.98, p))

        # Default: exact temperature match (same as "high")
        p = _normal_cdf(target_temp + 0.5, max_t, forecast_error) - \
            _normal_cdf(target_temp - 0.5, max_t, forecast_error)
        return max(0.02, min(0.50, p))

    @staticmethod
    def extract_weather_info(question: str) -> Optional[dict]:
        """Extract city, temperature, comparison type, and target date from a market question."""
        q = question.lower()

        # Skip non-weather questions
        weather_keywords = ["temperature", "temp", "weather", "high", "low", "rain",
                           "snow", "wind", "humidity", "precipitation"]
        if not any(kw in q for kw in weather_keywords):
            return None

        # Extract city
        city = None
        for key in WEATHER_CITIES:
            if key in q:
                city = key
                break

        if not city:
            return None

        # Extract temperature — handle both C and F
        is_fahrenheit = False
        temp_match = re.search(r'(\d+)\s*°?\s*[fF](?:\b|ahrenheit)', q)
        if temp_match:
            is_fahrenheit = True
        else:
            temp_match = re.search(r'(\d+)\s*°?\s*[cC](?:\b|elsius)', q)
        if not temp_match:
            temp_match = re.search(r'be\s+(\d+)', q)

        temp = int(temp_match.group(1)) if temp_match else None

        # Convert Fahrenheit to Celsius for internal use
        if temp is not None and is_fahrenheit:
            temp = round((temp - 32) * 5 / 9)

        # Determine comparison type
        comp = "exact"
        if any(kw in q for kw in ["highest", "high", "maximum", "or higher", "or more"]):
            comp = "high"
        elif any(kw in q for kw in ["lowest", "low", "minimum", "or lower", "or less"]):
            comp = "low"
        elif any(kw in q for kw in ["above", "over", "exceed", "at least"]):
            comp = "above"
        elif any(kw in q for kw in ["below", "under", "at most"]):
            comp = "below"

        # Extract target date index (0=today, 1=tomorrow, 2=day after)
        from datetime import datetime, timedelta
        target_date_idx = 0
        today = datetime.now()

        # Match "on April 2" or "April 2" patterns
        date_match = re.search(r'(?:on\s+)?(?:march|april|may|june|july)\s+(\d{1,2})', q)
        if date_match:
            month_map = {"march": 3, "april": 4, "may": 5, "june": 6, "july": 7}
            for month_name, month_num in month_map.items():
                if month_name in q:
                    try:
                        target_day = int(date_match.group(1))
                        target_date = today.replace(month=month_num, day=target_day)
                        delta = (target_date - today).days
                        if 0 <= delta <= 2:
                            target_date_idx = delta
                        elif delta < 0:
                            target_date_idx = 0  # Past date, use today's data
                        else:
                            target_date_idx = 2  # Beyond 3 days, use last available
                    except ValueError:
                        pass
                    break

        return {"city": city, "temp_c": temp, "comparison": comp, "target_date_idx": target_date_idx}
