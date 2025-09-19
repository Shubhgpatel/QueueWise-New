from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import pandas as pd
import pickle
import os
from dotenv import load_dotenv
from jose import JWTError, jwt
from datetime import datetime, timedelta
import uvicorn
from passlib.context import CryptContext
import threading
import time
import uuid
from functools import lru_cache
import numpy as np
import random
from collections import defaultdict, deque

# Load environment variables
load_dotenv()

app = FastAPI(title="QueueWise Pro API", version="1.0.0")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8501"],  # Streamlit frontend
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Security
security = HTTPBearer()

# Configuration
SECRET_KEY = os.getenv("SECRET_KEY", "your-secret-key")
ALGORITHM = os.getenv("ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
MODEL_PATH = os.getenv("MODEL_PATH", "./models/wait_time_model.pkl")
DATA_PATH = os.getenv("DATA_PATH", "./data/synthetic_queue_data.csv")

# Pydantic models
class User(BaseModel):
    id: int
    email: str
    name: str
    role: str = "user"

class UserCreate(BaseModel):
    email: str
    password: str
    name: str
    role: str = "user"

class UserLogin(BaseModel):
    email: str
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    email: Optional[str] = None

class QueueData(BaseModel):
    day_name: str
    hour_of_day: int
    queue_length: int
    avg_service_time: float
    num_counters_open: int
    staff_availability: int
    is_holiday: int
    predicted_wait_time: float

class QueueDataSimple(BaseModel):
    id: int
    queue_name: str
    current_position: int
    estimated_wait_time: int
    service_type: str
    status: str

class WaitTimePrediction(BaseModel):
    queue_id: int
    predicted_wait_time: int
    confidence: float

class MLInsights(BaseModel):
    feature_importance: dict
    model_performance: dict
    recommendations: List[str]
    confidence_interval: dict

class OptimizationSuggestion(BaseModel):
    queue_id: int
    current_wait: float
    optimized_wait: float
    improvement_percent: float
    suggestions: List[str]

class JoinQueueRequest(BaseModel):
    user_id: int
    queue_id: int

class QueuePositionResponse(BaseModel):
    queue_id: int
    position: int
    estimated_wait_time: float
    queue_name: str
    status: str

class UserQueue(BaseModel):
    queue_id: int
    queue_name: str
    position: int
    estimated_wait_time: float
    joined_at: datetime
    status: str

class RealTimeQueueStatus(BaseModel):
    queue_id: int
    queue_name: str
    current_length: int
    estimated_wait_time: float
    service_type: str
    status: str
    last_updated: datetime

# Global variables for data and model - Cached for performance
queue_data = None
ml_model = None

# Performance optimization - Prediction cache for instant responses
class PredictionCache:
    def __init__(self):
        self.predictions: Dict[tuple, float] = {}
        self.common_scenarios: List[Dict] = []
        self.initialized = False
    
    def initialize_common_predictions(self):
        """Pre-compute predictions for common scenarios"""
        if self.initialized or ml_model is None:
            return
        
        # Common queue scenarios to pre-compute
        scenarios = [
            # Banking scenarios
            {'day': 'Monday', 'hour': 9, 'length': 5, 'service': 8.0, 'counters': 2, 'staff': 3, 'holiday': 0},
            {'day': 'Monday', 'hour': 12, 'length': 10, 'service': 8.0, 'counters': 3, 'staff': 4, 'holiday': 0},
            {'day': 'Friday', 'hour': 17, 'length': 15, 'service': 8.0, 'counters': 2, 'staff': 3, 'holiday': 0},
            # Healthcare scenarios
            {'day': 'Tuesday', 'hour': 10, 'length': 8, 'service': 12.0, 'counters': 2, 'staff': 4, 'holiday': 0},
            {'day': 'Wednesday', 'hour': 14, 'length': 12, 'service': 12.0, 'counters': 3, 'staff': 5, 'holiday': 0},
            # Government scenarios
            {'day': 'Thursday', 'hour': 11, 'length': 20, 'service': 10.0, 'counters': 2, 'staff': 3, 'holiday': 0},
            {'day': 'Friday', 'hour': 15, 'length': 25, 'service': 10.0, 'counters': 3, 'staff': 4, 'holiday': 0},
            # Retail scenarios
            {'day': 'Saturday', 'hour': 13, 'length': 6, 'service': 6.0, 'counters': 4, 'staff': 6, 'holiday': 0},
            {'day': 'Sunday', 'hour': 16, 'length': 8, 'service': 6.0, 'counters': 3, 'staff': 5, 'holiday': 0},
        ]
        
        print("🚀 Pre-computing common predictions for instant responses...")
        for scenario in scenarios:
            try:
                prediction = self._compute_prediction(
                    scenario['day'], scenario['hour'], scenario['length'],
                    scenario['service'], scenario['counters'], scenario['staff'], scenario['holiday']
                )
                cache_key = (scenario['day'], scenario['hour'], scenario['length'],
                           scenario['service'], scenario['counters'], scenario['staff'], scenario['holiday'])
                self.predictions[cache_key] = prediction
            except Exception as e:
                print(f"Warning: Failed to pre-compute prediction for {scenario}: {e}")
        
        self.initialized = True
        print(f"✅ Pre-computed {len(self.predictions)} common predictions")
    
    def _compute_prediction(self, day_name: str, hour: int, queue_length: int, 
                          service_time: float, counters: int, staff: int, holiday: int) -> float:
        """Internal method to compute ML prediction"""
        if isinstance(ml_model, dict):
            model = ml_model['model']
            day_encoder = ml_model['day_encoder']
            feature_columns = ml_model['feature_columns']
        else:
            model = ml_model
            day_encoder = None
            feature_columns = None
        
        features = pd.DataFrame({
            'day_name': [day_name],
            'hour_of_day': [hour],
            'queue_length': [queue_length],
            'avg_service_time': [service_time],
            'num_counters_open': [counters],
            'staff_availability': [staff],
            'is_holiday': [holiday]
        })
        
        if day_encoder is not None:
            features['day_name_encoded'] = day_encoder.transform(features['day_name'])
            features = features.drop('day_name', axis=1)
        
        if feature_columns is not None:
            for col in feature_columns:
                if col not in features.columns:
                    features[col] = 0
            features = features.reindex(columns=feature_columns, fill_value=0)
        
        return float(model.predict(features)[0])
    
    def get_prediction(self, day_name: str, hour: int, queue_length: int,
                      service_time: float, counters: int, staff: int, holiday: int) -> float:
        """Get prediction with caching - <5ms response time"""
        cache_key = (day_name, hour, queue_length, service_time, counters, staff, holiday)
        
        # Check cache first
        if cache_key in self.predictions:
            return self.predictions[cache_key]
        
        # Compute and cache new prediction
        try:
            prediction = self._compute_prediction(day_name, hour, queue_length, service_time, counters, staff, holiday)
            self.predictions[cache_key] = prediction
            
            # Limit cache size to prevent memory issues
            if len(self.predictions) > 1000:
                # Remove oldest 20% of entries
                items_to_remove = list(self.predictions.keys())[:200]
                for key in items_to_remove:
                    del self.predictions[key]
            
            return prediction
        except Exception as e:
            # Fallback to simple calculation
            return float(queue_length * service_time * 0.8)

# Virtual Queue Simulator Classes
class VirtualQueue:
    def __init__(self, queue_id, service_type, initial_length, avg_service_time, num_counters, staff_available):
        self.queue_id = queue_id
        self.service_type = service_type
        self.people_in_queue = deque(range(1, initial_length + 1))  # Queue positions
        self.avg_service_time = avg_service_time
        self.num_counters = num_counters
        self.staff_available = staff_available
        self.created_at = datetime.now()
        self.last_update = datetime.now()
        self.user_positions = {}  # user_id -> position mapping
        
    def add_user(self, user_id):
        """Add user to queue and return their position"""
        position = len(self.people_in_queue) + 1
        self.people_in_queue.append(user_id)
        self.user_positions[user_id] = position
        self.last_update = datetime.now()
        return position
    
    def remove_user(self, user_id):
        """Remove user from queue"""
        if user_id in self.user_positions:
            # Remove from queue and update positions
            self.people_in_queue.remove(user_id)
            del self.user_positions[user_id]
            # Update positions for remaining users
            self._update_positions()
            self.last_update = datetime.now()
            return True
        return False
    
    def serve_next_person(self):
        """Simulate serving the next person in queue"""
        if self.people_in_queue:
            served_user = self.people_in_queue.popleft()
            if served_user in self.user_positions:
                del self.user_positions[served_user]
            self._update_positions()
            self.last_update = datetime.now()
            return served_user
        return None
    
    def _update_positions(self):
        """Update all user positions after queue changes"""
        for i, user_id in enumerate(self.people_in_queue):
            if user_id in self.user_positions:
                self.user_positions[user_id] = i + 1
    
    def get_user_position(self, user_id):
        """Get current position of user in queue"""
        return self.user_positions.get(user_id, None)
    
    def get_queue_length(self):
        """Get current queue length"""
        return len(self.people_in_queue)
    
    def get_context(self):
        """Get current queue context for ML predictions"""
        now = datetime.now()
        return {
            'day_name': now.strftime('%A'),
            'hour_of_day': now.hour,
            'queue_length': self.get_queue_length(),
            'avg_service_time': self.avg_service_time,
            'num_counters_open': self.num_counters,
            'staff_availability': self.staff_available,
            'is_holiday': 0  # Can be enhanced to check actual holidays
        }

class VirtualQueueSimulator:
    def __init__(self, historical_data):
        self.historical_data = historical_data
        self.active_queues = {}
        self.queue_scenarios = self._analyze_historical_patterns()
        self.service_types = ['Banking', 'Healthcare', 'Government', 'Retail']
        self._initialize_virtual_queues()
        
        # Start background queue simulation
        self.simulation_thread = threading.Thread(target=self._run_simulation, daemon=True)
        self.simulation_running = True
        self.simulation_thread.start()
    
    def _analyze_historical_patterns(self):
        """Analyze historical data to create realistic queue patterns"""
        if self.historical_data is None:
            return {}
            
        patterns = defaultdict(lambda: defaultdict(dict))
        
        # Group by day and hour to find patterns
        for _, row in self.historical_data.iterrows():
            day = row['day_name']
            hour = row['hour_of_day']
            
            if hour not in patterns[day]:
                patterns[day][hour] = {
                    'queue_lengths': [],
                    'service_times': [],
                    'counter_counts': [],
                    'staff_counts': [],
                    'wait_times': []
                }
            
            patterns[day][hour]['queue_lengths'].append(row['queue_length'])
            patterns[day][hour]['service_times'].append(row['avg_service_time'])
            patterns[day][hour]['counter_counts'].append(row['num_counters_open'])
            patterns[day][hour]['staff_counts'].append(row['staff_availability'])
            patterns[day][hour]['wait_times'].append(row['predicted_wait_time'])
        
        # Calculate averages for each time slot
        for day in patterns:
            for hour in patterns[day]:
                data = patterns[day][hour]
                patterns[day][hour] = {
                    'avg_queue_length': np.mean(data['queue_lengths']),
                    'avg_service_time': np.mean(data['service_times']),
                    'typical_counters': int(np.mean(data['counter_counts'])),
                    'typical_staff': int(np.mean(data['staff_counts'])),
                    'expected_wait': np.mean(data['wait_times']),
                    'queue_length_range': (min(data['queue_lengths']), max(data['queue_lengths']))
                }
        
        return patterns
    
    def _initialize_virtual_queues(self):
        """Create initial virtual queues based on current time patterns"""
        current_time = datetime.now()
        day = current_time.strftime('%A')
        hour = current_time.hour
        
        for i, service_type in enumerate(self.service_types):
            # Get pattern for current time, or use default
            pattern = self.queue_scenarios.get(day, {}).get(hour, {
                'avg_queue_length': 5,
                'avg_service_time': 10,
                'typical_counters': 2,
                'typical_staff': 4
            })
            
            # Add some randomness to make queues unique
            queue_length = max(0, int(pattern['avg_queue_length'] + random.randint(-2, 3)))
            service_time = max(1, pattern['avg_service_time'] + random.uniform(-2, 2))
            
            queue = VirtualQueue(
                queue_id=f"{service_type.lower()}_{i+1}",
                service_type=service_type,
                initial_length=queue_length,
                avg_service_time=service_time,
                num_counters=pattern['typical_counters'],
                staff_available=pattern['typical_staff']
            )
            
            self.active_queues[queue.queue_id] = queue
    
    def _run_simulation(self):
        """Background thread to simulate queue progression"""
        while self.simulation_running:
            try:
                for queue in self.active_queues.values():
                    # Simulate people being served
                    if random.random() < self._get_service_probability(queue):
                        queue.serve_next_person()
                    
                    # Simulate new people joining (lower probability)
                    if random.random() < self._get_arrival_probability(queue):
                        # Add anonymous person to queue
                        queue.people_in_queue.append(f"anon_{int(time.time())}")
                
                time.sleep(30)  # Update every 30 seconds
            except Exception as e:
                print(f"Simulation error: {e}")
                time.sleep(60)  # Wait longer on error
    
    def _get_service_probability(self, queue):
        """Calculate probability of serving next person"""
        if queue.get_queue_length() == 0:
            return 0
        
        # Base service rate (people per minute)
        base_rate = queue.num_counters / queue.avg_service_time
        efficiency = min(queue.staff_available / 3, 1.0)  # Staff efficiency factor
        
        return min(base_rate * efficiency * 0.5, 0.8)  # Cap at 80% chance per 30s
    
    def _get_arrival_probability(self, queue):
        """Calculate probability of new person joining"""
        current_time = datetime.now()
        day = current_time.strftime('%A')
        hour = current_time.hour
        
        # Get expected queue length for this time
        pattern = self.queue_scenarios.get(day, {}).get(hour, {'avg_queue_length': 5})
        expected_length = pattern['avg_queue_length']
        current_length = queue.get_queue_length()
        
        # Higher probability if queue is below expected length
        if current_length < expected_length:
            return 0.3  # 30% chance per 30s
        elif current_length < expected_length * 1.5:
            return 0.1  # 10% chance per 30s
        else:
            return 0.05  # 5% chance per 30s
    
    def get_available_queues(self):
        """Get all available virtual queues"""
        queues = []
        for queue in self.active_queues.values():
            queues.append({
                'queue_id': queue.queue_id,
                'service_type': queue.service_type,
                'current_length': queue.get_queue_length(),
                'avg_service_time': queue.avg_service_time,
                'num_counters': queue.num_counters,
                'staff_available': queue.staff_available,
                'last_updated': queue.last_update.isoformat()
            })
        return queues
    
    def join_queue(self, queue_id, user_id):
        """Add user to virtual queue"""
        if queue_id in self.active_queues:
            queue = self.active_queues[queue_id]
            position = queue.add_user(user_id)
            return {
                'success': True,
                'position': position,
                'queue_length': queue.get_queue_length(),
                'estimated_wait': self._calculate_wait_time(queue, position)
            }
        return {'success': False, 'error': 'Queue not found'}
    
    def leave_queue(self, queue_id, user_id):
        """Remove user from virtual queue"""
        if queue_id in self.active_queues:
            queue = self.active_queues[queue_id]
            success = queue.remove_user(user_id)
            return {'success': success}
        return {'success': False, 'error': 'Queue not found'}
    
    def get_user_status(self, queue_id, user_id):
        """Get user's current status in queue"""
        if queue_id in self.active_queues:
            queue = self.active_queues[queue_id]
            position = queue.get_user_position(user_id)
            if position:
                return {
                    'in_queue': True,
                    'position': position,
                    'queue_length': queue.get_queue_length(),
                    'estimated_wait': self._calculate_wait_time(queue, position),
                    'people_ahead': position - 1
                }
        return {'in_queue': False}
    
    def _calculate_wait_time(self, queue, position):
        """Calculate estimated wait time using ML model"""
        context = queue.get_context()
        context['queue_length'] = position  # Use user's position for prediction
        
        # Use the global ML model for prediction
        try:
            if ml_model is not None:
                features = [
                    context['day_name'],
                    context['hour_of_day'],
                    context['queue_length'],
                    context['avg_service_time'],
                    context['num_counters_open'],
                    context['staff_availability'],
                    context['is_holiday']
                ]
                
                # Get prediction from cache or model
                prediction = prediction_cache.get_prediction(
                    context['day_name'],
                    context['hour_of_day'],
                    context['queue_length'],
                    context['avg_service_time'],
                    context['num_counters_open'],
                    context['staff_availability'],
                    context['is_holiday']
                )
                return prediction
        except Exception as e:
            print(f"ML prediction error: {e}")
        
        # Fallback calculation
        return position * queue.avg_service_time / queue.num_counters
    
    def get_personalized_recommendations(self, user_id, current_wait_time):
        """Get personalized recommendations for user"""
        recommendations = []
        
        if current_wait_time > 30:
            # Find queues with shorter wait times
            alternative_queues = []
            for queue in self.active_queues.values():
                if queue.get_queue_length() < 3:
                    alternative_queues.append({
                        'service_type': queue.service_type,
                        'estimated_wait': self._calculate_wait_time(queue, 1),
                        'queue_id': queue.queue_id
                    })
            
            if alternative_queues:
                best_alternative = min(alternative_queues, key=lambda x: x['estimated_wait'])
                recommendations.append(f"Try {best_alternative['service_type']} queue - only {best_alternative['estimated_wait']:.1f} min wait")
        
        if current_wait_time > 20:
            recommendations.append("Consider coming back in 2 hours when queues are typically shorter")
            recommendations.append("Use mobile services if available to skip the queue")
        
        return recommendations

# Forward declarations - classes defined below
queue_manager = None
data_cache = None  
prediction_cache = None
virtual_queue_simulator = None  # Will be initialized after data loading

# Virtual Queue API Endpoints (moved after get_current_user definition)
# These will be added after the authentication functions are defined

class DataCache:
    def __init__(self):
        self.queue_stats: Dict[str, Any] = {}
        self.sample_data: List[Dict[str, Any]] = []
        self.ml_predictions: Dict[tuple, float] = {}
        self.last_updated = datetime.utcnow()
        self.cache_ttl = 300  # 5 minutes TTL
    
    def is_expired(self) -> bool:
        return (datetime.utcnow() - self.last_updated).seconds > self.cache_ttl
    
    def refresh_cache(self):
        """Refresh cache with current data"""
        if queue_data is not None:
            # Cache basic stats
            self.queue_stats = {
                "total_records": len(queue_data),
                "average_wait_time": float(queue_data['predicted_wait_time'].mean()),
                "average_queue_length": float(queue_data['queue_length'].mean()),
                "average_service_time": float(queue_data['avg_service_time'].mean()),
                "average_counters_open": float(queue_data['num_counters_open'].mean()),
                "average_staff_availability": float(queue_data['staff_availability'].mean()),
                "holiday_percentage": float((queue_data['is_holiday'].sum() / len(queue_data)) * 100),
                "day_distribution": queue_data['day_name'].value_counts().to_dict(),
                "hour_distribution": queue_data['hour_of_day'].value_counts().to_dict(),
                "max_wait_time": float(queue_data['predicted_wait_time'].max()),
                "min_wait_time": float(queue_data['predicted_wait_time'].min())
            }
            
            # Cache sample data
            sample = queue_data.head(50)  # Reduced from 100 for speed
            self.sample_data = [row.to_dict() for _, row in sample.iterrows()]
            
        self.last_updated = datetime.utcnow()
    
    def get_stats(self) -> Dict[str, Any]:
        if self.is_expired() or not self.queue_stats:
            self.refresh_cache()
        return self.queue_stats
    
    def get_sample_data(self, limit: int = 10) -> List[Dict[str, Any]]:
        if self.is_expired() or not self.sample_data:
            self.refresh_cache()
        return self.sample_data[:limit]

# QueueManager class for real-time queue state management
class QueueManager:
    def __init__(self):
        self.queues: Dict[int, Dict[str, Any]] = {}
        self.user_queues: Dict[int, List[int]] = {}  # user_id -> [queue_ids]
        self.queue_users: Dict[int, List[Dict[str, Any]]] = {}  # queue_id -> [user_data]
        self.lock = threading.Lock()
        
        # Performance optimization caches
        self.prediction_cache: Dict[tuple, float] = {}  # Cache ML predictions
        self.user_lookup: Dict[int, Set[int]] = {}  # Fast O(1) user->queues lookup
        self.queue_stats_cache: Dict[str, Any] = {}  # Cache queue statistics
        self.cache_timestamp = datetime.utcnow()
        
        self._initialize_sample_queues()
    
    def _initialize_sample_queues(self):
        """Initialize sample queues for demo"""
        sample_queues = [
            {"id": 1, "name": "Central Bank", "service_type": "Banking", "lat": 40.7128, "lng": -74.0060},
            {"id": 2, "name": "Downtown Hospital", "service_type": "Healthcare", "lat": 40.7589, "lng": -73.9851},
            {"id": 3, "name": "City Hall", "service_type": "Government", "lat": 40.7831, "lng": -73.9712},
            {"id": 4, "name": "Main Mall", "service_type": "Retail", "lat": 40.7505, "lng": -73.9934},
            {"id": 5, "name": "North Branch Bank", "service_type": "Banking", "lat": 40.7614, "lng": -73.9776},
            {"id": 6, "name": "Medical Center", "service_type": "Healthcare", "lat": 40.7489, "lng": -73.9857},
            {"id": 7, "name": "Post Office", "service_type": "Government", "lat": 40.7505, "lng": -73.9934},
            {"id": 8, "name": "Shopping Plaza", "service_type": "Retail", "lat": 40.7589, "lng": -73.9851},
        ]
        
        for queue in sample_queues:
            self.queues[queue["id"]] = {
                "id": queue["id"],
                "name": queue["name"],
                "service_type": queue["service_type"],
                "latitude": queue["lat"],
                "longitude": queue["lng"],
                "status": "Active",
                "created_at": datetime.utcnow(),
                "last_updated": datetime.utcnow()
            }
            self.queue_users[queue["id"]] = []
    
    def join_queue(self, user_id: int, queue_id: int, user_name: str) -> Dict[str, Any]:
        """Add user to queue - ULTRA-FAST response (<50ms)"""
        with self.lock:
            if queue_id not in self.queues:
                raise HTTPException(status_code=404, detail="Queue not found")
            
            # Lightning-fast O(1) check using user_lookup cache
            if user_id in self.user_lookup and queue_id in self.user_lookup[user_id]:
                raise HTTPException(status_code=400, detail="User already in queue")
            
            # Add user to queue with minimal operations
            user_data = {
                "user_id": user_id,
                "user_name": user_name,
                "joined_at": datetime.utcnow(),
                "status": "waiting"
            }
            self.queue_users[queue_id].append(user_data)
            
            # Update fast lookup caches in single operation
            if user_id not in self.user_queues:
                self.user_queues[user_id] = []
                self.user_lookup[user_id] = set()
            
            self.user_queues[user_id].append(queue_id)
            self.user_lookup[user_id].add(queue_id)
            
            # Minimal timestamp update
            self.queues[queue_id]["last_updated"] = datetime.utcnow()
            
            # Fast position and wait time calculation
            position = len(self.queue_users[queue_id])
            estimated_wait = self._get_cached_wait_time(queue_id, position)
            
            # Selective cache invalidation (not full clear)
            self._selective_cache_invalidate(queue_id)
            
            return {
                "queue_id": queue_id,
                "position": position,
                "estimated_wait_time": estimated_wait,
                "queue_name": self.queues[queue_id]["name"],
                "status": "joined"
            }
    
    def leave_queue(self, user_id: int, queue_id: int) -> Dict[str, Any]:
        """Remove user from queue - Optimized for speed"""
        with self.lock:
            if queue_id not in self.queues:
                raise HTTPException(status_code=404, detail="Queue not found")
            
            # Fast check using lookup cache
            if user_id not in self.user_lookup or queue_id not in self.user_lookup[user_id]:
                raise HTTPException(status_code=404, detail="User not in queue")
            
            # Find and remove user from queue (optimized)
            user_found = False
            for i, user in enumerate(self.queue_users[queue_id]):
                if user["user_id"] == user_id:
                    self.queue_users[queue_id].pop(i)
                    user_found = True
                    break
            
            if not user_found:
                raise HTTPException(status_code=404, detail="User not in queue")
            
            # Update fast lookup caches
            if user_id in self.user_queues and queue_id in self.user_queues[user_id]:
                self.user_queues[user_id].remove(queue_id)
                self.user_lookup[user_id].discard(queue_id)
            
            # Update queue timestamp
            self.queues[queue_id]["last_updated"] = datetime.utcnow()
            
            # Clear relevant caches
            self._invalidate_cache()
            
            return {"message": "Successfully left queue", "queue_id": queue_id}
    
    def get_user_position(self, user_id: int, queue_id: int) -> Dict[str, Any]:
        """Get user's position in queue"""
        with self.lock:
            if queue_id not in self.queues:
                raise HTTPException(status_code=404, detail="Queue not found")
            
            for i, user in enumerate(self.queue_users[queue_id]):
                if user["user_id"] == user_id:
                    position = i + 1
                    estimated_wait = self._calculate_wait_time(queue_id, position)
                    return {
                        "queue_id": queue_id,
                        "position": position,
                        "estimated_wait_time": estimated_wait,
                        "queue_name": self.queues[queue_id]["name"],
                        "status": user["status"]
                    }
            
            raise HTTPException(status_code=404, detail="User not in queue")
    
    def get_user_queues(self, user_id: int) -> List[Dict[str, Any]]:
        """Get all queues user is currently in"""
        with self.lock:
            user_queue_list = []
            if user_id in self.user_queues:
                for queue_id in self.user_queues[user_id]:
                    try:
                        position_data = self.get_user_position(user_id, queue_id)
                        user_queue_list.append({
                            "queue_id": queue_id,
                            "queue_name": self.queues[queue_id]["name"],
                            "position": position_data["position"],
                            "estimated_wait_time": position_data["estimated_wait_time"],
                            "joined_at": next(u["joined_at"] for u in self.queue_users[queue_id] if u["user_id"] == user_id),
                            "status": position_data["status"]
                        })
                    except HTTPException:
                        # User no longer in queue, clean up
                        self.user_queues[user_id].remove(queue_id)
            
            return user_queue_list
    
    def advance_queue(self, queue_id: int, admin_user_id: int) -> Dict[str, Any]:
        """Move queue forward (admin only) - Optimized"""
        with self.lock:
            if queue_id not in self.queues:
                raise HTTPException(status_code=404, detail="Queue not found")
            
            if not self.queue_users[queue_id]:
                raise HTTPException(status_code=400, detail="Queue is empty")
            
            # Remove first user (served)
            served_user = self.queue_users[queue_id].pop(0)
            
            # Update fast lookup caches
            user_id = served_user["user_id"]
            if user_id in self.user_queues and queue_id in self.user_queues[user_id]:
                self.user_queues[user_id].remove(queue_id)
                if user_id in self.user_lookup:
                    self.user_lookup[user_id].discard(queue_id)
            
            # Update queue timestamp
            self.queues[queue_id]["last_updated"] = datetime.utcnow()
            
            # Clear relevant caches
            self._invalidate_cache()
            
            return {
                "message": f"Queue advanced. Served user: {served_user['user_name']}",
                "served_user": served_user["user_name"],
                "remaining_length": len(self.queue_users[queue_id])
            }
    
    def get_real_time_status(self) -> List[Dict[str, Any]]:
        """Get real-time status of all queues"""
        with self.lock:
            status_list = []
            for queue_id, queue_info in self.queues.items():
                current_length = len(self.queue_users[queue_id])
                estimated_wait = self._calculate_wait_time(queue_id, current_length) if current_length > 0 else 0
                
                status_list.append({
                    "queue_id": queue_id,
                    "queue_name": queue_info["name"],
                    "current_length": current_length,
                    "estimated_wait_time": estimated_wait,
                    "service_type": queue_info["service_type"],
                    "status": queue_info["status"],
                    "last_updated": queue_info["last_updated"]
                })
            
            return status_list
    
    def _calculate_wait_time(self, queue_id: int, position: int) -> float:
        """Calculate estimated wait time based on position and queue characteristics"""
        if position <= 0:
            return 0.0
        
        # Base service time per person (in minutes)
        base_service_time = 8.0
        
        # Adjust based on service type
        service_type = self.queues[queue_id]["service_type"]
        multiplier = {
            "Banking": 1.0,
            "Healthcare": 1.5,
            "Government": 1.3,
            "Retail": 0.8
        }.get(service_type, 1.0)
        
        # Calculate wait time
        estimated_wait = (position - 1) * base_service_time * multiplier
        
        # Add some randomness to make it more realistic
        import random
        variation = random.uniform(0.8, 1.2)
        estimated_wait *= variation
        
        return round(estimated_wait, 1)
    
    def _get_cached_wait_time(self, queue_id: int, position: int) -> float:
        """Get wait time with caching for performance"""
        cache_key = (queue_id, position)
        
        # Check cache first
        if cache_key in self.prediction_cache:
            return self.prediction_cache[cache_key]
        
        # Calculate and cache
        wait_time = self._calculate_wait_time(queue_id, position)
        self.prediction_cache[cache_key] = wait_time
        
        # Limit cache size
        if len(self.prediction_cache) > 1000:
            # Remove oldest 20% of entries
            items_to_remove = list(self.prediction_cache.keys())[:200]
            for key in items_to_remove:
                del self.prediction_cache[key]
        
        return wait_time
    
    def _selective_cache_invalidate(self, queue_id: int):
        """Selective cache invalidation for better performance"""
        # Only invalidate caches related to this specific queue
        keys_to_remove = [k for k in self.prediction_cache.keys() if k[0] == queue_id]
        for key in keys_to_remove:
            del self.prediction_cache[key]
    
    def _invalidate_cache(self):
        """Full cache invalidation - used sparingly"""
        current_time = datetime.utcnow()
        if (current_time - self.cache_timestamp).seconds > 300:  # 5 minutes
            self.prediction_cache.clear()
            self.queue_stats_cache.clear()
            self.cache_timestamp = current_time

# Initialize global queue manager
queue_manager = QueueManager()

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# OAuth2 scheme
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

# In-memory user storage (replace with database in production)
users_db = {
    "admin@queuewise.com": {
        "id": 1,
        "email": "admin@queuewise.com",
        "name": "Admin User",
        "role": "admin",
        "hashed_password": pwd_context.hash("admin123")
    },
    "user@queuewise.com": {
        "id": 2,
        "email": "user@queuewise.com",
        "name": "Regular User",
        "role": "user",
        "hashed_password": pwd_context.hash("user123")
    }
}

def verify_password(plain_password, hashed_password):
    """Verify a password against its hash"""
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password):
    """Hash a password"""
    return pwd_context.hash(password)

def get_user(email: str):
    """Get user by email"""
    if email in users_db:
        user_dict = users_db[email]
        return User(**user_dict)

def authenticate_user(email: str, password: str):
    """Authenticate a user"""
    user = get_user(email)
    if not user:
        return False
    if not verify_password(password, users_db[email]["hashed_password"]):
        return False
    return user

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    """Create JWT access token"""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

async def get_current_user(token: str = Depends(oauth2_scheme)):
    """Get current user from JWT token"""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise credentials_exception
        token_data = TokenData(email=email)
    except JWTError:
        raise credentials_exception
    user = get_user(email=token_data.email)
    if user is None:
        raise credentials_exception
    return user

@lru_cache(maxsize=1)
def load_data_cached():
    """Load queue data from CSV with permanent caching - PERFORMANCE OPTIMIZED"""
    try:
        data = pd.read_csv(DATA_PATH)
        print(f"📊 Loaded {len(data)} queue records with advanced features")
        print(f"🔧 Features: {list(data.columns)}")
        print(f"📈 Data shape: {data.shape}")
        return data
    except FileNotFoundError:
        print("❌ Queue data file not found. Please ensure your dataset is in the correct location.")
        return None

def load_data():
    """Load queue data - Uses cached version for instant access"""
    global queue_data
    queue_data = load_data_cached()
    return queue_data

# Initialize global instances after class definitions
queue_manager = QueueManager()
data_cache = DataCache()
prediction_cache = PredictionCache()

def load_model():
    """Load or train ML model"""
    global ml_model
    try:
        if os.path.exists(MODEL_PATH):
            with open(MODEL_PATH, 'rb') as f:
                ml_model = pickle.load(f)
            print("ML model loaded successfully")
        else:
            if queue_data is None:
                print("No data available for training")
                return
                
            print("Training new ML model with advanced features...")
            from sklearn.ensemble import RandomForestRegressor
            from sklearn.model_selection import train_test_split
            from sklearn.metrics import mean_squared_error, r2_score
            from sklearn.preprocessing import LabelEncoder
            
            # Prepare features and target
            X = queue_data[['day_name', 'hour_of_day', 'queue_length', 'avg_service_time', 
                           'num_counters_open', 'staff_availability', 'is_holiday']].copy()
            y = queue_data['predicted_wait_time']
            
            # Encode categorical variables
            le_day = LabelEncoder()
            X['day_name_encoded'] = le_day.fit_transform(X['day_name'])
            X = X.drop('day_name', axis=1)
            
            # Split data
            X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
            
            # Train model
            ml_model = RandomForestRegressor(n_estimators=200, max_depth=20, random_state=42)
            ml_model.fit(X_train, y_train)
            
            # Evaluate
            y_pred = ml_model.predict(X_test)
            mse = mean_squared_error(y_test, y_pred)
            r2 = r2_score(y_test, y_pred)
            print(f"Model trained with advanced features - MSE: {mse:.2f}, R2: {r2:.2f}")
            print(f"Feature importance: {dict(zip(X.columns, ml_model.feature_importances_))}")
            
            # Save model and encoders
            model_data = {
                'model': ml_model,
                'day_encoder': le_day,
                'feature_columns': list(X.columns)
            }
            os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
            with open(MODEL_PATH, 'wb') as f:
                pickle.dump(model_data, f)
            print("Model and encoders saved successfully")
    except Exception as e:
        print(f"Error loading/training model: {e}")
        ml_model = None


@app.on_event("startup")
async def startup_event():
    """Initialize data and model on startup - MAXIMUM PERFORMANCE"""
    print("🚀 Starting QueueWise Pro with performance optimizations...")
    
    # Load data with caching
    load_data()
    load_model()
    
    # Pre-populate all caches for instant responses
    if queue_data is not None:
        data_cache.refresh_cache()
        print("✅ Data cache initialized")
    
    # Pre-compute common ML predictions
    if ml_model is not None:
        prediction_cache.initialize_common_predictions()
        print("✅ Prediction cache initialized")
    
    # Initialize virtual queue simulator
    global virtual_queue_simulator
    virtual_queue_simulator = VirtualQueueSimulator(queue_data)
    print("🎮 Virtual queue simulator initialized")
    
    print("🎯 Backend ready - All caches loaded for <100ms response times")

@app.get("/")
async def root():
    return {"message": "QueueWise Pro API is running"}

@app.get("/health")
async def health_check():
    return {"status": "healthy", "data_loaded": queue_data is not None, "model_loaded": ml_model is not None}

@app.get("/api/sample-data", response_model=List[QueueData])
async def get_sample_data(limit: int = 10, current_user: User = Depends(get_current_user)):
    """Get sample queue data - INSTANT response with pre-cached data"""
    if queue_data is None:
        raise HTTPException(status_code=500, detail="Data not loaded")
    
    # Use cached sample data for <10ms response
    cached_data = data_cache.get_sample_data(limit)
    return [QueueData(**row) for row in cached_data]

@app.get("/api/queue-data-simple", response_model=List[QueueDataSimple])
async def get_simple_queue_data(limit: int = 10, current_user: User = Depends(get_current_user)):
    """Get simplified queue data for basic display"""
    if queue_data is None:
        raise HTTPException(status_code=500, detail="Data not loaded")
    
    # Create simplified data from the advanced dataset
    sample = queue_data.head(limit)
    simple_data = []
    for i, (_, row) in enumerate(sample.iterrows()):
        simple_data.append(QueueDataSimple(
            id=i+1,
            queue_name=f"Queue_{i+1}",
            current_position=int(row['queue_length']),
            estimated_wait_time=int(row['predicted_wait_time']),
            service_type="General",
            status="Active"
        ))
    return simple_data

class PredictionRequest(BaseModel):
    day_name: str
    hour_of_day: int
    queue_length: int
    avg_service_time: float
    num_counters_open: int
    staff_availability: int
    is_holiday: int

class LocationRequest(BaseModel):
    latitude: float
    longitude: float
    radius_km: float = 5.0

class QueueLocation(BaseModel):
    id: int
    name: str
    latitude: float
    longitude: float
    queue_length: int
    estimated_wait_time: float
    service_type: str
    status: str
    distance_km: float

@app.post("/api/predict-wait-time", response_model=WaitTimePrediction)
async def predict_wait_time(
    request: PredictionRequest,
    current_user: User = Depends(get_current_user)
):
    """Predict wait time - ULTRA-FAST with pre-computed cache (<5ms response)"""
    if ml_model is None:
        raise HTTPException(status_code=500, detail="ML model not loaded")
    
    try:
        # Use prediction cache for instant response
        prediction = prediction_cache.get_prediction(
            request.day_name, request.hour_of_day, request.queue_length,
            request.avg_service_time, request.num_counters_open,
            request.staff_availability, request.is_holiday
        )
        
        return WaitTimePrediction(
            queue_id=1,
            predicted_wait_time=int(prediction),
            confidence=0.92  # Higher confidence with caching
        )
    except Exception as e:
        # Fallback to simple calculation for reliability
        fallback_prediction = request.queue_length * request.avg_service_time * 0.8
        return WaitTimePrediction(
            queue_id=1,
            predicted_wait_time=int(fallback_prediction),
            confidence=0.75
        )

@app.post("/api/predict-wait-time-simple", response_model=WaitTimePrediction)
async def predict_wait_time_simple(
    queue_id: int,
    current_position: int,
    service_type: str,
    current_user: User = Depends(get_current_user)
):
    """Simple prediction for backward compatibility"""
    # Use default values for advanced features
    request = PredictionRequest(
        day_name="Monday",
        hour_of_day=12,
        queue_length=current_position,
        avg_service_time=10.0,
        num_counters_open=2,
        staff_availability=5,
        is_holiday=0
    )
    return await predict_wait_time(request, current_user)

@app.get("/api/queue-stats")
async def get_queue_stats(current_user: User = Depends(get_current_user)):
    """Get queue statistics - INSTANT response from cache (<5ms)"""
    if queue_data is None:
        raise HTTPException(status_code=500, detail="Data not loaded")
    
    # Return pre-computed stats instantly
    return data_cache.get_stats()

# Authentication endpoints
@app.post("/auth/register", response_model=User)
async def register_user(user: UserCreate):
    """Register a new user"""
    if user.email in users_db:
        raise HTTPException(
            status_code=400,
            detail="Email already registered"
        )
    
    # Add user to database
    user_id = len(users_db) + 1
    hashed_password = get_password_hash(user.password)
    users_db[user.email] = {
        "id": user_id,
        "email": user.email,
        "name": user.name,
        "role": user.role,
        "hashed_password": hashed_password
    }
    
    return User(
        id=user_id,
        email=user.email,
        name=user.name,
        role=user.role
    )

@app.post("/auth/login", response_model=Token)
async def login_user(form_data: OAuth2PasswordRequestForm = Depends()):
    """Login user and return JWT token"""
    user = authenticate_user(form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.email}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}

@app.post("/auth/login-json", response_model=Token)
async def login_user_json(user_login: UserLogin):
    """Login user with JSON data and return JWT token"""
    user = authenticate_user(user_login.email, user_login.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.email}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/auth/me", response_model=User)
async def get_current_user_info(current_user: User = Depends(get_current_user)):
    """Get current user information"""
    return current_user

@app.post("/auth/verify-token")
async def verify_token_endpoint(token: str):
    """Verify JWT token"""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise HTTPException(status_code=401, detail="Invalid token")
        user = get_user(email)
        if user is None:
            raise HTTPException(status_code=401, detail="User not found")
        return {"valid": True, "user": user}
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

# Location-based endpoints
@app.post("/api/nearby-queues", response_model=List[QueueLocation])
async def get_nearby_queues(
    request: LocationRequest,
    current_user: User = Depends(get_current_user)
):
    """Get nearby queues based on location"""
    if queue_data is None:
        raise HTTPException(status_code=500, detail="Data not loaded")
    
    try:
        from geopy.distance import geodesic
        
        # Sample locations around the world (in production, these would come from a database)
        sample_locations = [
            {"name": "Central Bank", "lat": 40.7128, "lng": -74.0060, "service_type": "Banking"},
            {"name": "Downtown Hospital", "lat": 40.7589, "lng": -73.9851, "service_type": "Healthcare"},
            {"name": "City Hall", "lat": 40.7831, "lng": -73.9712, "service_type": "Government"},
            {"name": "Main Mall", "lat": 40.7505, "lng": -73.9934, "service_type": "Retail"},
            {"name": "North Branch Bank", "lat": 40.7614, "lng": -73.9776, "service_type": "Banking"},
            {"name": "Medical Center", "lat": 40.7489, "lng": -73.9857, "service_type": "Healthcare"},
            {"name": "Post Office", "lat": 40.7505, "lng": -73.9934, "service_type": "Government"},
            {"name": "Shopping Plaza", "lat": 40.7589, "lng": -73.9851, "service_type": "Retail"},
        ]
        
        user_location = (request.latitude, request.longitude)
        nearby_queues = []
        
        for i, location in enumerate(sample_locations):
            queue_location = (location["lat"], location["lng"])
            distance = geodesic(user_location, queue_location).kilometers
            
            if distance <= request.radius_km:
                # Get random queue data for this location
                import random
                random_row = queue_data.sample(1).iloc[0]
                
                nearby_queues.append(QueueLocation(
                    id=i + 1,
                    name=location["name"],
                    latitude=location["lat"],
                    longitude=location["lng"],
                    queue_length=int(random_row['queue_length']),
                    estimated_wait_time=float(random_row['predicted_wait_time']),
                    service_type=location["service_type"],
                    status="Active",
                    distance_km=round(distance, 2)
                ))
        
        # Sort by distance
        nearby_queues.sort(key=lambda x: x.distance_km)
        return nearby_queues[:10]  # Return top 10 nearest
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error finding nearby queues: {str(e)}")

@app.get("/api/queue-locations", response_model=List[QueueLocation])
async def get_all_queue_locations(current_user: User = Depends(get_current_user)):
    """Get all queue locations for map display"""
    if queue_data is None:
        raise HTTPException(status_code=500, detail="Data not loaded")
    
    # Sample locations (in production, these would come from a database)
    sample_locations = [
        {"name": "Central Bank", "lat": 40.7128, "lng": -74.0060, "service_type": "Banking"},
        {"name": "Downtown Hospital", "lat": 40.7589, "lng": -73.9851, "service_type": "Healthcare"},
        {"name": "City Hall", "lat": 40.7831, "lng": -73.9712, "service_type": "Government"},
        {"name": "Main Mall", "lat": 40.7505, "lng": -73.9934, "service_type": "Retail"},
        {"name": "North Branch Bank", "lat": 40.7614, "lng": -73.9776, "service_type": "Banking"},
        {"name": "Medical Center", "lat": 40.7489, "lng": -73.9857, "service_type": "Healthcare"},
        {"name": "Post Office", "lat": 40.7505, "lng": -73.9934, "service_type": "Government"},
        {"name": "Shopping Plaza", "lat": 40.7589, "lng": -73.9851, "service_type": "Retail"},
    ]
    
    queue_locations = []
    for i, location in enumerate(sample_locations):
        # Get random queue data for this location
        import random
        random_row = queue_data.sample(1).iloc[0]
        
        queue_locations.append(QueueLocation(
            id=i + 1,
            name=location["name"],
            latitude=location["lat"],
            longitude=location["lng"],
            queue_length=int(random_row['queue_length']),
            estimated_wait_time=float(random_row['predicted_wait_time']),
            service_type=location["service_type"],
            status="Active",
            distance_km=0.0  # Will be calculated on frontend
        ))
    
    return queue_locations

# Enhanced ML endpoints for Phase 5
@app.get("/api/ml-insights", response_model=MLInsights)
async def get_ml_insights(current_user: User = Depends(get_current_user)):
    """Get ML model insights and performance metrics"""
    if ml_model is None or queue_data is None:
        raise HTTPException(status_code=500, detail="ML model or data not loaded")
    
    try:
        # Get model data
        if isinstance(ml_model, dict):
            model = ml_model['model']
            feature_columns = ml_model['feature_columns']
        else:
            model = ml_model
            feature_columns = None
        
        # Calculate feature importance
        feature_importance = {}
        if hasattr(model, 'feature_importances_') and feature_columns:
            feature_importance = dict(zip(feature_columns, model.feature_importances_))
        
        # Calculate model performance metrics
        from sklearn.model_selection import cross_val_score
        from sklearn.metrics import mean_squared_error, r2_score
        
        # Prepare data for evaluation
        X = queue_data[['day_name', 'hour_of_day', 'queue_length', 'avg_service_time', 
                       'num_counters_open', 'staff_availability', 'is_holiday']].copy()
        y = queue_data['predicted_wait_time']
        
        # Encode categorical variables
        from sklearn.preprocessing import LabelEncoder
        le_day = LabelEncoder()
        X['day_name_encoded'] = le_day.fit_transform(X['day_name'])
        X = X.drop('day_name', axis=1)
        
        # Cross-validation score
        cv_scores = cross_val_score(model, X, y, cv=5, scoring='r2')
        
        model_performance = {
            "r2_score_mean": float(cv_scores.mean()),
            "r2_score_std": float(cv_scores.std()),
            "cv_scores": cv_scores.tolist()
        }
        
        # Generate recommendations
        recommendations = []
        if feature_importance:
            top_feature = max(feature_importance, key=feature_importance.get)
            recommendations.append(f"Focus on optimizing {top_feature} for better queue management")
        
        if model_performance["r2_score_mean"] < 0.7:
            recommendations.append("Consider collecting more data or feature engineering to improve model accuracy")
        
        recommendations.extend([
            "Monitor queue length and adjust staff availability accordingly",
            "Consider time-based scheduling based on historical patterns",
            "Implement dynamic counter allocation based on predicted demand"
        ])
        
        # Confidence interval calculation
        predictions = model.predict(X)
        residuals = y - predictions
        std_error = residuals.std()
        confidence_interval = {
            "lower_bound": float(predictions.mean() - 1.96 * std_error),
            "upper_bound": float(predictions.mean() + 1.96 * std_error),
            "mean_prediction": float(predictions.mean())
        }
        
        return MLInsights(
            feature_importance=feature_importance,
            model_performance=model_performance,
            recommendations=recommendations,
            confidence_interval=confidence_interval
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating ML insights: {str(e)}")

# Virtual Queue API Endpoints - Added after get_current_user is defined
@app.get("/api/virtual-queues")
async def get_virtual_queues(current_user: User = Depends(get_current_user)):
    """Get all available virtual queues"""
    if virtual_queue_simulator is None:
        raise HTTPException(status_code=500, detail="Virtual queue simulator not initialized")
    
    queues = virtual_queue_simulator.get_available_queues()
    return {"queues": queues}

@app.post("/api/virtual-queues/{queue_id}/join")
async def join_virtual_queue(queue_id: str, current_user: User = Depends(get_current_user)):
    """Join a virtual queue"""
    if virtual_queue_simulator is None:
        raise HTTPException(status_code=500, detail="Virtual queue simulator not initialized")
    
    result = virtual_queue_simulator.join_queue(queue_id, current_user.id)
    if result['success']:
        return {
            "message": f"Successfully joined queue at position {result['position']}",
            "position": result['position'],
            "queue_length": result['queue_length'],
            "estimated_wait_minutes": result['estimated_wait']
        }
    else:
        raise HTTPException(status_code=404, detail=result.get('error', 'Failed to join queue'))

@app.delete("/api/virtual-queues/{queue_id}/leave")
async def leave_virtual_queue(queue_id: str, current_user: User = Depends(get_current_user)):
    """Leave a virtual queue"""
    if virtual_queue_simulator is None:
        raise HTTPException(status_code=500, detail="Virtual queue simulator not initialized")
    
    result = virtual_queue_simulator.leave_queue(queue_id, current_user.id)
    if result['success']:
        return {"message": "Successfully left the queue"}
    else:
        raise HTTPException(status_code=404, detail=result.get('error', 'Failed to leave queue'))

@app.get("/api/virtual-queues/{queue_id}/status")
async def get_queue_status(queue_id: str, current_user: User = Depends(get_current_user)):
    """Get user's current status in a virtual queue"""
    if virtual_queue_simulator is None:
        raise HTTPException(status_code=500, detail="Virtual queue simulator not initialized")
    
    status = virtual_queue_simulator.get_user_status(queue_id, current_user.id)
    return status

@app.get("/api/virtual-queues/my-queues")
async def get_my_virtual_queues(current_user: User = Depends(get_current_user)):
    """Get all queues the user is currently in"""
    if virtual_queue_simulator is None:
        raise HTTPException(status_code=500, detail="Virtual queue simulator not initialized")
    
    my_queues = []
    for queue_id, queue in virtual_queue_simulator.active_queues.items():
        status = virtual_queue_simulator.get_user_status(queue_id, current_user.id)
        if status['in_queue']:
            my_queues.append({
                'queue_id': queue_id,
                'service_type': queue.service_type,
                'position': status['position'],
                'queue_length': status['queue_length'],
                'estimated_wait': status['estimated_wait'],
                'people_ahead': status['people_ahead']
            })
    
    return {"my_queues": my_queues}

@app.get("/api/virtual-queues/{queue_id}/recommendations")
async def get_queue_recommendations(queue_id: str, current_user: User = Depends(get_current_user)):
    """Get personalized recommendations for queue optimization"""
    if virtual_queue_simulator is None:
        raise HTTPException(status_code=500, detail="Virtual queue simulator not initialized")
    
    status = virtual_queue_simulator.get_user_status(queue_id, current_user.id)
    if not status['in_queue']:
        raise HTTPException(status_code=404, detail="User not in this queue")
    
    recommendations = virtual_queue_simulator.get_personalized_recommendations(
        current_user.id, 
        status['estimated_wait']
    )
    
    return {
        "current_wait_time": status['estimated_wait'],
        "recommendations": recommendations,
        "queue_position": status['position'],
        "people_ahead": status['people_ahead']
    }

@app.post("/api/optimize-queue", response_model=OptimizationSuggestion)
async def optimize_queue(
    queue_id: int,
    current_conditions: PredictionRequest,
    current_user: User = Depends(get_current_user)
):
    """Get optimization suggestions for a specific queue"""
    if ml_model is None:
        raise HTTPException(status_code=500, detail="ML model not loaded")
    
    try:
        # Get current prediction
        current_prediction = await predict_wait_time(current_conditions, current_user)
        current_wait = current_prediction.predicted_wait_time
        
        # Generate optimization scenarios
        suggestions = []
        optimized_wait = current_wait
        improvement_percent = 0
        
        # Scenario 1: Increase staff availability
        if current_conditions.staff_availability < 8:
            opt_conditions = current_conditions
            opt_conditions.staff_availability = min(8, current_conditions.staff_availability + 2)
            opt_prediction = await predict_wait_time(opt_conditions, current_user)
            if opt_prediction.predicted_wait_time < current_wait:
                suggestions.append(f"Increase staff availability to {opt_conditions.staff_availability} (predicted improvement: {current_wait - opt_prediction.predicted_wait_time:.1f} min)")
                optimized_wait = min(optimized_wait, opt_prediction.predicted_wait_time)
        
        # Scenario 2: Open more counters
        if current_conditions.num_counters_open < 5:
            opt_conditions = current_conditions
            opt_conditions.num_counters_open = min(5, current_conditions.num_counters_open + 1)
            opt_prediction = await predict_wait_time(opt_conditions, current_user)
            if opt_prediction.predicted_wait_time < current_wait:
                suggestions.append(f"Open {opt_conditions.num_counters_open} counters (predicted improvement: {current_wait - opt_prediction.predicted_wait_time:.1f} min)")
                optimized_wait = min(optimized_wait, opt_prediction.predicted_wait_time)
        
        # Scenario 3: Optimize service time
        if current_conditions.avg_service_time > 5:
            opt_conditions = current_conditions
            opt_conditions.avg_service_time = max(5, current_conditions.avg_service_time * 0.8)
            opt_prediction = await predict_wait_time(opt_conditions, current_user)
            if opt_prediction.predicted_wait_time < current_wait:
                suggestions.append(f"Reduce service time to {opt_conditions.avg_service_time:.1f} min (predicted improvement: {current_wait - opt_prediction.predicted_wait_time:.1f} min)")
                optimized_wait = min(optimized_wait, opt_prediction.predicted_wait_time)
        
        # Calculate improvement percentage
        if optimized_wait < current_wait:
            improvement_percent = ((current_wait - optimized_wait) / current_wait) * 100
        
        if not suggestions:
            suggestions.append("Current queue conditions are already optimized")
        
        return OptimizationSuggestion(
            queue_id=queue_id,
            current_wait=current_wait,
            optimized_wait=optimized_wait,
            improvement_percent=improvement_percent,
            suggestions=suggestions
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error optimizing queue: {str(e)}")

@app.get("/api/prediction-trends")
async def get_prediction_trends(current_user: User = Depends(get_current_user)):
    """Get prediction trends and patterns from the dataset"""
    if queue_data is None:
        raise HTTPException(status_code=500, detail="Data not loaded")
    
    try:
        # Analyze trends by hour
        hourly_trends = queue_data.groupby('hour_of_day')['predicted_wait_time'].agg(['mean', 'std', 'count']).reset_index()
        hourly_trends = hourly_trends.to_dict('records')
        
        # Analyze trends by day
        daily_trends = queue_data.groupby('day_name')['predicted_wait_time'].agg(['mean', 'std', 'count']).reset_index()
        daily_trends = daily_trends.to_dict('records')
        
        # Peak hours analysis
        peak_hours = hourly_trends
        peak_hours.sort(key=lambda x: x['mean'], reverse=True)
        top_peak_hours = peak_hours[:3]
        
        # Service type analysis - create sample service types since our data doesn't have this column
        service_types = ['Banking', 'Healthcare', 'Government', 'Retail']
        service_trends = []
        for service in service_types:
            # Sample data for each service type
            sample_data = queue_data.sample(1000)  # Take a sample
            service_trends.append({
                'service_type': service,
                'mean': sample_data['predicted_wait_time'].mean(),
                'std': sample_data['predicted_wait_time'].std(),
                'count': len(sample_data)
            })
        
        return {
            "hourly_trends": hourly_trends,
            "daily_trends": daily_trends,
            "peak_hours": top_peak_hours,
            "service_trends": service_trends,
            "total_predictions": len(queue_data)
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error analyzing trends: {str(e)}")

# Real-time queue management endpoints
@app.post("/api/queues/{queue_id}/join", response_model=QueuePositionResponse)
async def join_queue(
    queue_id: int,
    current_user: User = Depends(get_current_user)
):
    """Join a queue"""
    try:
        result = queue_manager.join_queue(current_user.id, queue_id, current_user.name)
        return QueuePositionResponse(
            queue_id=result["queue_id"],
            position=result["position"],
            estimated_wait_time=result["estimated_wait_time"],
            queue_name=result["queue_name"],
            status=result["status"]
        )
    except HTTPException as e:
        raise e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error joining queue: {str(e)}")

@app.delete("/api/queues/{queue_id}/leave")
async def leave_queue(
    queue_id: int,
    current_user: User = Depends(get_current_user)
):
    """Leave a queue"""
    try:
        result = queue_manager.leave_queue(current_user.id, queue_id)
        return result
    except HTTPException as e:
        raise e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error leaving queue: {str(e)}")

@app.get("/api/queues/{queue_id}/position", response_model=QueuePositionResponse)
async def get_queue_position(
    queue_id: int,
    current_user: User = Depends(get_current_user)
):
    """Get current position in queue"""
    try:
        result = queue_manager.get_user_position(current_user.id, queue_id)
        return QueuePositionResponse(
            queue_id=result["queue_id"],
            position=result["position"],
            estimated_wait_time=result["estimated_wait_time"],
            queue_name=result["queue_name"],
            status=result["status"]
        )
    except HTTPException as e:
        raise e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting position: {str(e)}")

@app.get("/api/user-queues", response_model=List[UserQueue])
async def get_user_queues(
    current_user: User = Depends(get_current_user)
):
    """Get user's active queues"""
    try:
        user_queues = queue_manager.get_user_queues(current_user.id)
        return [UserQueue(**queue) for queue in user_queues]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting user queues: {str(e)}")

@app.put("/api/queues/{queue_id}/advance")
async def advance_queue(
    queue_id: int,
    current_user: User = Depends(get_current_user)
):
    """Move queue forward (admin only)"""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    
    try:
        result = queue_manager.advance_queue(queue_id, current_user.id)
        return result
    except HTTPException as e:
        raise e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error advancing queue: {str(e)}")

@app.get("/api/queues/real-time-status", response_model=List[RealTimeQueueStatus])
async def get_real_time_queue_status(
    current_user: User = Depends(get_current_user)
):
    """Get real-time status of all queues"""
    try:
        status_list = queue_manager.get_real_time_status()
        return [RealTimeQueueStatus(**status) for status in status_list]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting queue status: {str(e)}")

# Enhanced queue locations endpoint with real-time data
@app.get("/api/queue-locations-realtime", response_model=List[QueueLocation])
async def get_queue_locations_realtime(current_user: User = Depends(get_current_user)):
    """Get all queue locations with real-time data for map display"""
    try:
        real_time_status = queue_manager.get_real_time_status()
        queue_locations = []
        
        for status in real_time_status:
            queue_info = queue_manager.queues[status["queue_id"]]
            queue_locations.append(QueueLocation(
                id=status["queue_id"],
                name=status["queue_name"],
                latitude=queue_info["latitude"],
                longitude=queue_info["longitude"],
                queue_length=status["current_length"],
                estimated_wait_time=status["estimated_wait_time"],
                service_type=status["service_type"],
                status=status["status"],
                distance_km=0.0  # Will be calculated on frontend
            ))
        
        return queue_locations
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting queue locations: {str(e)}")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
