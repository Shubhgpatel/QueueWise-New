import streamlit as st
import requests
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, timedelta
import folium
from streamlit_folium import st_folium
import time
from dotenv import load_dotenv
import os
import asyncio
import threading
import random
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configuration
API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")
SECRET_KEY = os.getenv("SECRET_KEY", "your-secret-key")

# Page configuration
st.set_page_config(
    page_title="QueueWise Pro",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Initialize session state
if 'authenticated' not in st.session_state:
    st.session_state.authenticated = False
if 'user_role' not in st.session_state:
    st.session_state.user_role = None
if 'access_token' not in st.session_state:
    st.session_state.access_token = None
if 'user_info' not in st.session_state:
    st.session_state.user_info = None

# Performance optimization - Session state caching with persistence
if 'user_queues_cache' not in st.session_state:
    st.session_state.user_queues_cache = []
if 'queue_status_cache' not in st.session_state:
    st.session_state.queue_status_cache = []
if 'last_sync_time' not in st.session_state:
    st.session_state.last_sync_time = datetime.now()
if 'pending_actions' not in st.session_state:
    st.session_state.pending_actions = []
if 'cache_valid' not in st.session_state:
    st.session_state.cache_valid = False
if 'background_sync_enabled' not in st.session_state:
    st.session_state.background_sync_enabled = True
if 'sync_interval' not in st.session_state:
    st.session_state.sync_interval = 15  # seconds
if 'error_count' not in st.session_state:
    st.session_state.error_count = 0

# UI state management - No rerun needed
if 'login_success' not in st.session_state:
    st.session_state.login_success = False
if 'queue_advanced' not in st.session_state:
    st.session_state.queue_advanced = False
if 'location_detected' not in st.session_state:
    st.session_state.location_detected = False
if 'logged_out' not in st.session_state:
    st.session_state.logged_out = False
if 'optimistic_updates' not in st.session_state:
    st.session_state.optimistic_updates = {}
if 'page_cache' not in st.session_state:
    st.session_state.page_cache = {}

# Performance monitoring
if 'performance_metrics' not in st.session_state:
    st.session_state.performance_metrics = {
        'api_response_times': [],
        'cache_hit_rate': 0,
        'sync_success_rate': 100,
        'last_performance_check': datetime.now()
    }
if 'sync_status' not in st.session_state:
    st.session_state.sync_status = 'healthy'
if 'connection_quality' not in st.session_state:
    st.session_state.connection_quality = 'excellent'

def login_page():
    """Display login/signup page"""
    st.title("🔐 QueueWise Pro - Login")
    
    col1, col2 = st.columns([1, 1])
    
    with col1:
        st.subheader("Sign In")
        with st.form("login_form"):
            email = st.text_input("Email", placeholder="Enter your email")
            password = st.text_input("Password", type="password", placeholder="Enter your password")
            login_submitted = st.form_submit_button("Sign In", use_container_width=True)
            
            if login_submitted:
                if email and password:
                    # Authenticate with backend
                    login_data = {"email": email, "password": password}
                    response = requests.post(f"{API_BASE_URL}/auth/login-json", json=login_data)
                    
                    if response.status_code == 200:
                        token_data = response.json()
                        st.session_state.access_token = token_data["access_token"]
                        
                        # Get user info
                        user_response = requests.get(
                            f"{API_BASE_URL}/auth/me",
                            headers={"Authorization": f"Bearer {st.session_state.access_token}"}
                        )
                        
                        if user_response.status_code == 200:
                            user_info = user_response.json()
                            st.session_state.authenticated = True
                            st.session_state.user_role = user_info["role"]
                            st.session_state.user_info = user_info
                            st.session_state.login_success = True  # Trigger UI update without rerun
                        else:
                            st.error("Failed to get user information")
                    else:
                        st.error("Invalid credentials")
                else:
                    st.error("Please fill in all fields")
    
    with col2:
        st.subheader("Sign Up")
        with st.form("signup_form"):
            new_email = st.text_input("Email", key="signup_email", placeholder="Enter your email")
            new_name = st.text_input("Name", key="signup_name", placeholder="Enter your name")
            new_password = st.text_input("Password", type="password", key="signup_password", placeholder="Enter your password")
            confirm_password = st.text_input("Confirm Password", type="password", key="confirm_password", placeholder="Confirm your password")
            signup_submitted = st.form_submit_button("Sign Up", use_container_width=True)
            
            if signup_submitted:
                if new_email and new_name and new_password and confirm_password:
                    if new_password == confirm_password:
                        # Register with backend
                        register_data = {
                            "email": new_email,
                            "password": new_password,
                            "name": new_name,
                            "role": "user"
                        }
                        response = requests.post(f"{API_BASE_URL}/auth/register", json=register_data)
                        
                        if response.status_code == 200:
                            st.success("Account created successfully! Please sign in.")
                        else:
                            error_detail = response.json().get("detail", "Registration failed")
                            st.error(f"Registration failed: {error_detail}")
                    else:
                        st.error("Passwords do not match")
                else:
                    st.error("Please fill in all fields")
        
        st.markdown("---")
        st.subheader("Demo Accounts")
        st.info("**Admin:** admin@queuewise.com / admin123")
        st.info("**User:** user@queuewise.com / user123")

def make_api_request(endpoint, method="GET", data=None, use_cache=True):
    """Make API request with caching, performance monitoring, and error handling"""
    start_time = datetime.now()
    
    # Check cache first for GET requests
    if method == "GET" and use_cache and st.session_state.cache_valid:
        cache_key = f"{method}_{endpoint}"
        if cache_key in st.session_state.page_cache:
            # Record cache hit
            update_performance_metrics('cache_hit', start_time)
            return st.session_state.page_cache[cache_key]
    
    try:
        headers = {}
        if st.session_state.access_token:
            headers["Authorization"] = f"Bearer {st.session_state.access_token}"
        
        url = f"{API_BASE_URL}{endpoint}"
        
        if method == "GET":
            response = requests.get(url, headers=headers, timeout=30)
        elif method == "POST":
            response = requests.post(url, json=data, headers=headers, timeout=30)
        elif method == "PUT":
            response = requests.put(url, json=data, headers=headers, timeout=30)
        elif method == "DELETE":
            response = requests.delete(url, headers=headers, timeout=30)
        
        # Record API response time
        response_time = (datetime.now() - start_time).total_seconds() * 1000  # ms
        update_performance_metrics('api_response', start_time, response_time)
        
        if response.status_code == 200:
            result = response.json()
            # Cache successful GET requests
            if method == "GET" and use_cache:
                cache_key = f"{method}_{endpoint}"
                st.session_state.page_cache[cache_key] = result
            
            # Update connection quality based on response time
            update_connection_quality(response_time)
            return result
        else:
            st.error(f"API Error: {response.status_code}")
            update_performance_metrics('api_error', start_time)
            return None
    
    except requests.exceptions.RequestException as e:
        st.error(f"Connection error: {str(e)}")
        update_performance_metrics('connection_error', start_time)
        update_connection_quality(None)  # Connection failed
        return None
    except Exception as e:
        st.error("Cannot connect to backend API. Please ensure the backend is running.")
        update_performance_metrics('general_error', start_time)
        return None

def invalidate_cache():
    """Invalidate all cached data"""
    st.session_state.cache_valid = False
    st.session_state.user_queues_cache = []
    st.session_state.queue_status_cache = []

def optimistic_join_queue(queue_id, queue_name, estimated_wait):
    """Optimistically update UI when joining queue - INSTANT feedback"""
    # Add to pending actions for background sync
    action = {
        "type": "join",
        "queue_id": queue_id,
        "queue_name": queue_name,
        "estimated_wait": estimated_wait,
        "timestamp": datetime.now(),
        "status": "pending"
    }
    st.session_state.pending_actions.append(action)
    
    # Optimistically add to user queues cache for instant UI update
    optimistic_queue = {
        "queue_id": queue_id,
        "queue_name": queue_name,
        "position": 1,  # Optimistic position - will be corrected by API
        "estimated_wait_time": estimated_wait,
        "joined_at": datetime.now().isoformat(),
        "status": "waiting",
        "optimistic": True  # Mark as optimistic update
    }
    st.session_state.user_queues_cache.append(optimistic_queue)
    
    # Store optimistic update for UI feedback
    st.session_state.optimistic_updates[f"join_{queue_id}"] = {
        "action": "joined",
        "queue_name": queue_name,
        "timestamp": datetime.now(),
        "success": True
    }

def optimistic_leave_queue(queue_id):
    """Optimistically update UI when leaving queue - INSTANT feedback"""
    # Find queue name for feedback
    queue_name = "Queue"
    for q in st.session_state.user_queues_cache:
        if q["queue_id"] == queue_id:
            queue_name = q["queue_name"]
            break
    
    # Add to pending actions for background sync
    action = {
        "type": "leave",
        "queue_id": queue_id,
        "queue_name": queue_name,
        "timestamp": datetime.now(),
        "status": "pending"
    }
    st.session_state.pending_actions.append(action)
    
    # Optimistically remove from user queues cache for instant UI update
    st.session_state.user_queues_cache = [
        q for q in st.session_state.user_queues_cache 
        if q["queue_id"] != queue_id
    ]
    
    # Store optimistic update for UI feedback
    st.session_state.optimistic_updates[f"leave_{queue_id}"] = {
        "action": "left",
        "queue_name": queue_name,
        "timestamp": datetime.now(),
        "success": True
    }

def background_sync():
    """Background synchronization with error recovery and optimistic update reconciliation"""
    if not st.session_state.background_sync_enabled or not st.session_state.authenticated:
        return
    
    try:
        # Check if cache needs refresh (based on time)
        time_since_sync = datetime.now() - st.session_state.last_sync_time
        if time_since_sync.total_seconds() > st.session_state.sync_interval:
            
            # Process pending actions first
            process_pending_actions()
            
            # Sync user queues with optimistic update reconciliation
            user_queues = make_api_request("/api/user-queues")
            if user_queues is not None:
                # Merge optimistic updates with server data
                reconciled_queues = reconcile_optimistic_updates(user_queues)
                st.session_state.user_queues_cache = reconciled_queues
                st.session_state.cache_valid = True
                st.session_state.last_sync_time = datetime.now()
                st.session_state.error_count = 0  # Reset error count on success
            
            # Sync queue status
            queue_status = make_api_request("/api/queues/real-time-status")
            if queue_status is not None:
                st.session_state.queue_status_cache = queue_status
    
    except Exception as e:
        st.session_state.error_count += 1
        # Exponential backoff on errors
        if st.session_state.error_count > 3:
            st.session_state.sync_interval = min(60, st.session_state.sync_interval * 2)
        
        # Disable background sync after too many errors
        if st.session_state.error_count > 10:
            st.session_state.background_sync_enabled = False

def process_pending_actions():
    """Process pending optimistic actions with the server"""
    if not st.session_state.pending_actions:
        return
    
    processed_actions = []
    for action in st.session_state.pending_actions:
        if action["status"] == "pending":
            try:
                if action["type"] == "join":
                    result = make_api_request(f"/api/queues/{action['queue_id']}/join", method="POST")
                    if result:
                        action["status"] = "completed"
                        # Update optimistic feedback
                        if f"join_{action['queue_id']}" in st.session_state.optimistic_updates:
                            st.session_state.optimistic_updates[f"join_{action['queue_id']}"]["confirmed"] = True
                        # Force refresh user queues after successful join
                        invalidate_cache()
                elif action["type"] == "leave":
                    result = make_api_request(f"/api/queues/{action['queue_id']}/leave", method="DELETE")
                    if result:
                        action["status"] = "completed"
                        # Update optimistic feedback
                        if f"leave_{action['queue_id']}" in st.session_state.optimistic_updates:
                            st.session_state.optimistic_updates[f"leave_{action['queue_id']}"]["confirmed"] = True
                        # Force refresh user queues after successful leave
                        invalidate_cache()
            except Exception as e:
                action["status"] = "failed"
                action["error"] = str(e)
        
        processed_actions.append(action)
    
    # Keep only recent actions for reference
    cutoff_time = datetime.now() - timedelta(minutes=5)
    st.session_state.pending_actions = [
        action for action in processed_actions 
        if action["timestamp"] > cutoff_time
    ]

def reconcile_optimistic_updates(server_data):
    """Reconcile optimistic updates with server data"""
    # Remove optimistic flags and merge with server data
    reconciled = []
    for queue in server_data:
        queue["optimistic"] = False  # Mark as confirmed by server
        reconciled.append(queue)
    
    return reconciled

def should_auto_refresh():
    """Determine if auto-refresh should trigger"""
    if not st.session_state.cache_valid:
        return True
    
    time_since_sync = datetime.now() - st.session_state.last_sync_time
    return time_since_sync.total_seconds() > st.session_state.sync_interval

def update_performance_metrics(event_type, start_time, response_time=None):
    """Update performance metrics for monitoring"""
    metrics = st.session_state.performance_metrics
    
    if event_type == 'api_response' and response_time:
        metrics['api_response_times'].append({
            'timestamp': start_time,
            'response_time': response_time
        })
        # Keep only last 50 measurements
        if len(metrics['api_response_times']) > 50:
            metrics['api_response_times'] = metrics['api_response_times'][-50:]
    
    elif event_type == 'cache_hit':
        # Update cache hit rate calculation
        pass  # Handled in connection quality update
    
    elif event_type in ['api_error', 'connection_error', 'general_error']:
        # Update sync success rate
        current_rate = metrics.get('sync_success_rate', 100)
        metrics['sync_success_rate'] = max(0, current_rate - 5)  # Decrease by 5%
        
        # Update sync status
        if metrics['sync_success_rate'] < 50:
            st.session_state.sync_status = 'critical'
        elif metrics['sync_success_rate'] < 80:
            st.session_state.sync_status = 'degraded'
        else:
            st.session_state.sync_status = 'healthy'
    
    metrics['last_performance_check'] = datetime.now()

def update_connection_quality(response_time):
    """Update connection quality based on response time"""
    if response_time is None:
        st.session_state.connection_quality = 'poor'
    elif response_time < 100:
        st.session_state.connection_quality = 'excellent'
    elif response_time < 300:
        st.session_state.connection_quality = 'good'
    elif response_time < 1000:
        st.session_state.connection_quality = 'fair'
    else:
        st.session_state.connection_quality = 'poor'

def get_performance_status():
    """Get current performance status for display"""
    metrics = st.session_state.performance_metrics
    
    # Calculate average response time
    if metrics['api_response_times']:
        avg_response_time = sum(r['response_time'] for r in metrics['api_response_times'][-10:]) / min(10, len(metrics['api_response_times']))
    else:
        avg_response_time = 0
    
    return {
        'avg_response_time': avg_response_time,
        'sync_success_rate': metrics['sync_success_rate'],
        'connection_quality': st.session_state.connection_quality,
        'sync_status': st.session_state.sync_status,
        'cache_valid': st.session_state.cache_valid,
        'pending_actions': len(st.session_state.pending_actions)
    }

def display_performance_dashboard():
    """Display performance monitoring dashboard"""
    st.subheader("🚀 Performance Dashboard")
    
    status = get_performance_status()
    
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        # Response time indicator
        if status['avg_response_time'] < 100:
            st.success(f"⚡ {status['avg_response_time']:.0f}ms")
        elif status['avg_response_time'] < 300:
            st.warning(f"⏱️ {status['avg_response_time']:.0f}ms")
        else:
            st.error(f"🐌 {status['avg_response_time']:.0f}ms")
        st.caption("Avg Response Time")
    
    with col2:
        # Connection quality
        quality_icons = {
            'excellent': '🟢 Excellent',
            'good': '🟡 Good', 
            'fair': '🟠 Fair',
            'poor': '🔴 Poor'
        }
        st.metric("Connection", quality_icons.get(status['connection_quality'], '❓ Unknown'))
    
    with col3:
        # Sync status
        sync_icons = {
            'healthy': '✅ Healthy',
            'degraded': '⚠️ Degraded',
            'critical': '🚨 Critical'
        }
        st.metric("Sync Status", sync_icons.get(status['sync_status'], '❓ Unknown'))
    
    with col4:
        # Pending actions
        if status['pending_actions'] == 0:
            st.success("✅ All Synced")
        else:
            st.info(f"⏳ {status['pending_actions']} Pending")
        st.caption("Background Tasks")
    
    # Performance controls
    col1, col2, col3 = st.columns(3)
    
    with col1:
        if st.button("🔄 Force Sync", help="Force immediate background sync"):
            background_sync()
            st.success("Sync triggered!")
    
    with col2:
        if st.button("🗑️ Clear Cache", help="Clear all cached data"):
            invalidate_cache()
            st.session_state.page_cache = {}
            st.success("Cache cleared!")
    
    with col3:
        sync_enabled = st.checkbox(
            "Auto Sync", 
            value=st.session_state.background_sync_enabled,
            help="Enable/disable background synchronization"
        )
        st.session_state.background_sync_enabled = sync_enabled

def admin_dashboard():
    """Admin dashboard with queue management and analytics"""
    st.title("👨‍💼 Admin Dashboard")
    
    # Sidebar navigation
    with st.sidebar:
        st.header("Navigation")
        page = st.selectbox("Select Page", ["Overview", "Queue Management", "Analytics", "ML Insights", "User Management"])
    
    if page == "Overview":
        st.header("📊 System Overview")
        
        # Get queue statistics
        stats = make_api_request("/api/queue-stats")
        if stats:
            col1, col2, col3, col4 = st.columns(4)
            
            with col1:
                st.metric("Total Records", stats["total_records"])
            with col2:
                st.metric("Avg Wait Time", f"{stats['average_wait_time']:.1f} min")
            with col3:
                st.metric("Avg Queue Length", f"{stats['average_queue_length']:.1f}")
            with col4:
                st.metric("Holiday %", f"{stats['holiday_percentage']:.1f}%")
            
            # Additional metrics
            col5, col6, col7, col8 = st.columns(4)
            with col5:
                st.metric("Avg Service Time", f"{stats['average_service_time']:.1f} min")
            with col6:
                st.metric("Avg Counters", f"{stats['average_counters_open']:.1f}")
            with col7:
                st.metric("Avg Staff", f"{stats['average_staff_availability']:.1f}")
            with col8:
                st.metric("Max Wait Time", f"{stats['max_wait_time']:.1f} min")
        
        # Day distribution
        if stats and "day_distribution" in stats:
            st.subheader("Day of Week Distribution")
            day_df = pd.DataFrame(list(stats["day_distribution"].items()), columns=["Day", "Count"])
            fig = px.pie(day_df, values="Count", names="Day", title="Records by Day of Week")
            st.plotly_chart(fig, use_container_width=True)
        
        # Hour distribution
        if stats and "hour_distribution" in stats:
            st.subheader("Hour of Day Distribution")
            hour_df = pd.DataFrame(list(stats["hour_distribution"].items()), columns=["Hour", "Count"])
            hour_df = hour_df.sort_values("Hour")
            fig = px.bar(hour_df, x="Hour", y="Count", title="Records by Hour of Day")
            st.plotly_chart(fig, use_container_width=True)
    
    elif page == "Queue Management":
        st.header("🎯 Real-Time Queue Management")
        
        # Auto-refresh controls
        col1, col2, col3 = st.columns([2, 1, 1])
        with col1:
            st.write("")
        with col2:
            auto_refresh = st.checkbox("Auto-refresh (30s)", key="admin_auto_refresh")
        with col3:
            if st.button("🔄 Refresh Now", key="admin_refresh_now"):
                invalidate_cache()
                st.success("✅ Cache refreshed!")
        
        # Use cached queue status for instant loading
        queue_status = st.session_state.queue_status_cache
        if not queue_status or not st.session_state.cache_valid:
            # Only make API call if cache is empty or invalid
            with st.spinner("🔄 Loading queue status..."):
                api_status = make_api_request("/api/queues/real-time-status")
                if api_status:
                    queue_status = api_status
                    st.session_state.queue_status_cache = queue_status
                    st.session_state.cache_valid = True
                    st.session_state.last_sync_time = datetime.now()
        
        if queue_status:
            st.subheader(f"📋 Real-Time Queue Status ({len(queue_status)} queues)")
            
            # Summary metrics
            total_people = sum(q['current_length'] for q in queue_status)
            avg_wait = sum(q['estimated_wait_time'] for q in queue_status) / len(queue_status) if queue_status else 0
            active_queues = len([q for q in queue_status if q['status'] == 'Active'])
            
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("Active Queues", active_queues)
            with col2:
                st.metric("Total People Waiting", total_people)
            with col3:
                st.metric("Average Wait Time", f"{avg_wait:.1f} min")
            with col4:
                st.metric("System Status", "🟢 Online")
            
            # Queue management table
            st.subheader("🛠️ Queue Controls")
            
            for queue in queue_status:
                with st.container():
                    col1, col2, col3, col4, col5, col6 = st.columns([2, 1, 1, 1, 1, 1])
                    
                    with col1:
                        st.write(f"**{queue['queue_name']}**")
                        st.write(f"📍 {queue['service_type']}")
                    
                    with col2:
                        # Color-coded queue length
                        if queue['current_length'] == 0:
                            st.success("Empty")
                        elif queue['current_length'] <= 5:
                            st.info(f"{queue['current_length']} people")
                        elif queue['current_length'] <= 15:
                            st.warning(f"{queue['current_length']} people")
                        else:
                            st.error(f"{queue['current_length']} people")
                    
                    with col3:
                        st.metric("Est. Wait", f"{queue['estimated_wait_time']:.1f} min")
                    
                    with col4:
                        # Status indicator
                        if queue['status'] == 'Active':
                            st.success("🟢 Active")
                        else:
                            st.error("🔴 Inactive")
                    
                    with col5:
                        # Advance queue button (only if queue has people)
                        if queue['current_length'] > 0:
                            if st.button("Next Person", key=f"advance_{queue['queue_id']}", type="primary"):
                                result = make_api_request(f"/api/queues/{queue['queue_id']}/advance", method="PUT")
                                if result:
                                    st.success(f"Served: {result['served_user']}")
                                    st.info(f"Remaining: {result['remaining_length']} people")
                                    # Update session state instead of rerun
                                    st.session_state.queue_advanced = True
                                    invalidate_cache()
                        else:
                            st.write("—")
                    
                    with col6:
                        st.write(f"*Updated: {queue['last_updated'][:16].replace('T', ' ')}*")
                    
                    st.divider()
            
            # Non-blocking background sync with performance monitoring
            if auto_refresh and should_auto_refresh():
                background_sync()
                st.session_state.last_auto_refresh = datetime.now()
        
        else:
            st.error("Unable to load queue data. Please check the backend connection.")
        
        # Queue analytics section
        st.subheader("📈 Queue Analytics")
        if queue_status:
            # Create analytics charts
            queue_df = pd.DataFrame(queue_status)
            
            col1, col2 = st.columns(2)
            with col1:
                # Queue length by service type
                service_summary = queue_df.groupby('service_type')['current_length'].sum().reset_index()
                fig = px.bar(service_summary, x='service_type', y='current_length', 
                           title="People Waiting by Service Type")
                st.plotly_chart(fig, use_container_width=True)
            
            with col2:
                # Wait time by queue
                fig = px.bar(queue_df, x='queue_name', y='estimated_wait_time', 
                           title="Estimated Wait Time by Queue")
                fig.update_layout(xaxis_tickangle=45)
                st.plotly_chart(fig, use_container_width=True)
    
    elif page == "Analytics":
        st.header("📈 Analytics")
        
        # Get sample data for analytics
        queue_data = make_api_request("/api/sample-data?limit=100")
        if queue_data:
            df = pd.DataFrame(queue_data)
            
            # Wait time distribution
            st.subheader("Wait Time Distribution")
            fig = px.histogram(df, x="predicted_wait_time", nbins=20, title="Distribution of Predicted Wait Times")
            st.plotly_chart(fig, use_container_width=True)
            
            # Queue length vs wait time
            st.subheader("Queue Length vs Wait Time")
            fig = px.scatter(df, x="queue_length", y="predicted_wait_time", 
                           color="day_name", title="Queue Length vs Predicted Wait Time")
            st.plotly_chart(fig, use_container_width=True)
            
            # Hour vs wait time
            st.subheader("Hour of Day vs Wait Time")
            fig = px.scatter(df, x="hour_of_day", y="predicted_wait_time", 
                           color="is_holiday", title="Hour of Day vs Predicted Wait Time")
            st.plotly_chart(fig, use_container_width=True)
            
            # Service time vs wait time
            st.subheader("Service Time vs Wait Time")
            fig = px.scatter(df, x="avg_service_time", y="predicted_wait_time", 
                           color="num_counters_open", title="Average Service Time vs Predicted Wait Time")
            st.plotly_chart(fig, use_container_width=True)
    
    elif page == "ML Insights":
        st.header("🤖 ML Insights & Model Performance")
        
        # Get ML insights
        insights = make_api_request("/api/ml-insights")
        if insights:
            # Model performance overview
            st.subheader("📊 Model Performance Overview")
            col1, col2, col3, col4 = st.columns(4)
            
            with col1:
                st.metric("R² Score", f"{insights['model_performance']['r2_score_mean']:.3f}")
            with col2:
                st.metric("CV Std Dev", f"{insights['model_performance']['r2_score_std']:.3f}")
            with col3:
                st.metric("Model Confidence", f"{(insights['model_performance']['r2_score_mean'] * 100):.1f}%")
            with col4:
                st.metric("Total Predictions", "10,000")
            
            # Feature importance
            if insights['feature_importance']:
                st.subheader("🎯 Feature Importance Analysis")
                importance_df = pd.DataFrame(list(insights['feature_importance'].items()), columns=['Feature', 'Importance'])
                importance_df = importance_df.sort_values('Importance', ascending=True)
                
                fig = px.bar(importance_df, x='Importance', y='Feature', orientation='h', 
                           title="Feature Importance (Higher = More Important)")
                fig.update_layout(height=400)
                st.plotly_chart(fig, use_container_width=True)
            
            # Cross-validation scores
            st.subheader("📈 Cross-Validation Performance")
            cv_scores = insights['model_performance']['cv_scores']
            cv_df = pd.DataFrame({'Fold': range(1, len(cv_scores) + 1), 'R² Score': cv_scores})
            
            fig = px.line(cv_df, x='Fold', y='R² Score', markers=True, 
                         title="Cross-Validation Scores Across Folds")
            fig.add_hline(y=insights['model_performance']['r2_score_mean'], 
                         line_dash="dash", line_color="red",
                         annotation_text=f"Mean: {insights['model_performance']['r2_score_mean']:.3f}")
            st.plotly_chart(fig, use_container_width=True)
            
            # Recommendations
            st.subheader("💡 AI-Powered Recommendations")
            for i, rec in enumerate(insights['recommendations'], 1):
                st.info(f"**{i}.** {rec}")
            
            # Confidence intervals
            st.subheader("📊 Prediction Confidence Analysis")
            ci = insights['confidence_interval']
            
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Mean Prediction", f"{ci['mean_prediction']:.1f} min")
            with col2:
                st.metric("Lower Bound (95%)", f"{ci['lower_bound']:.1f} min")
            with col3:
                st.metric("Upper Bound (95%)", f"{ci['upper_bound']:.1f} min")
            
            # Prediction trends
            st.subheader("📈 Historical Trends Analysis")
            trends = make_api_request("/api/prediction-trends")
            if trends:
                # Hourly trends
                hourly_df = pd.DataFrame(trends['hourly_trends'])
                fig = px.line(hourly_df, x='hour_of_day', y='mean', 
                            title="Average Wait Time by Hour of Day",
                            labels={'hour_of_day': 'Hour of Day', 'mean': 'Average Wait Time (min)'})
                st.plotly_chart(fig, use_container_width=True)
                
                # Daily trends
                daily_df = pd.DataFrame(trends['daily_trends'])
                fig = px.bar(daily_df, x='day_name', y='mean', 
                           title="Average Wait Time by Day of Week",
                           labels={'day_name': 'Day of Week', 'mean': 'Average Wait Time (min)'})
                st.plotly_chart(fig, use_container_width=True)
                
                # Peak hours analysis
                st.subheader("⏰ Peak Hours Analysis")
                peak_hours = trends['peak_hours']
                peak_df = pd.DataFrame(peak_hours)
                
                col1, col2 = st.columns(2)
                with col1:
                    st.write("**Top 3 Peak Hours:**")
                    for i, hour in enumerate(peak_hours, 1):
                        st.write(f"{i}. Hour {hour['hour_of_day']}: {hour['mean']:.1f} min avg wait")
                
                with col2:
                    st.write("**Service Type Performance:**")
                    service_df = pd.DataFrame(trends['service_trends'])
                    for _, service in service_df.iterrows():
                        st.write(f"• {service['service_type']}: {service['mean']:.1f} min avg")
        
        # System optimization suggestions
        st.subheader("⚡ System Optimization Dashboard")
        st.info("Use the optimization tools below to improve queue management efficiency")
        
        with st.expander("🔧 Queue Optimization Tool", expanded=False):
            with st.form("admin_optimization_form"):
                st.write("Enter queue conditions to get optimization suggestions:")
                
                col1, col2 = st.columns(2)
                with col1:
                    opt_day = st.selectbox("Day of Week", ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"], key="admin_opt_day")
                    opt_hour = st.number_input("Hour of Day", min_value=0, max_value=23, value=12, key="admin_opt_hour")
                    opt_queue_length = st.number_input("Queue Length", min_value=0, value=5, key="admin_opt_queue_length")
                with col2:
                    opt_service_time = st.number_input("Service Time (min)", min_value=0.1, value=10.0, step=0.1, key="admin_opt_service_time")
                    opt_counters = st.number_input("Counters Open", min_value=1, value=2, key="admin_opt_counters")
                    opt_staff = st.number_input("Staff Available", min_value=1, value=5, key="admin_opt_staff")
                
                opt_holiday = st.selectbox("Is Holiday", [0, 1], format_func=lambda x: "Yes" if x == 1 else "No", key="admin_opt_holiday")
                
                if st.form_submit_button("Get Optimization Analysis"):
                    opt_data = {
                        "day_name": opt_day,
                        "hour_of_day": opt_hour,
                        "queue_length": opt_queue_length,
                        "avg_service_time": opt_service_time,
                        "num_counters_open": opt_counters,
                        "staff_availability": opt_staff,
                        "is_holiday": opt_holiday
                    }
                    
                    optimization = make_api_request("/api/optimize-queue", method="POST", data=opt_data)
                    if optimization:
                        st.success("🎯 Optimization Analysis Complete!")
                        
                        col1, col2, col3, col4 = st.columns(4)
                        with col1:
                            st.metric("Current Wait", f"{optimization['current_wait']:.1f} min")
                        with col2:
                            st.metric("Optimized Wait", f"{optimization['optimized_wait']:.1f} min")
                        with col3:
                            st.metric("Improvement", f"{optimization['improvement_percent']:.1f}%")
                        with col4:
                            st.metric("Savings", f"{optimization['current_wait'] - optimization['optimized_wait']:.1f} min")
                        
                        st.subheader("💡 Optimization Recommendations")
                        for i, suggestion in enumerate(optimization['suggestions'], 1):
                            st.write(f"**{i}.** {suggestion}")
    
    # Get sample data for analytics
    queue_data = make_api_request("/api/sample-data?limit=100")
    if queue_data:
        df = pd.DataFrame(queue_data)
        
        # Wait time distribution
        st.subheader("Wait Time Distribution")
        fig = px.histogram(df, x="predicted_wait_time", nbins=20, title="Distribution of Predicted Wait Times")
        st.plotly_chart(fig, use_container_width=True)
        
        # Queue length vs wait time
        st.subheader("Queue Length vs Wait Time")
        fig = px.scatter(df, x="queue_length", y="predicted_wait_time", 
                       color="day_name", title="Queue Length vs Predicted Wait Time")
        st.plotly_chart(fig, use_container_width=True)
        
        # Hour vs wait time
        st.subheader("Hour of Day vs Wait Time")
        fig = px.scatter(df, x="hour_of_day", y="predicted_wait_time", 
                       color="is_holiday", title="Hour of Day vs Predicted Wait Time")
        st.plotly_chart(fig, use_container_width=True)
        
        # Service time vs wait time
        st.subheader("Service Time vs Wait Time")
        fig = px.scatter(df, x="avg_service_time", y="predicted_wait_time", 
                       color="num_counters_open", title="Average Service Time vs Predicted Wait Time")
        st.plotly_chart(fig, use_container_width=True)

    elif page == "ML Insights":
        st.header("🤖 ML Insights & Model Performance")
        
        # Get ML insights
        insights = make_api_request("/api/ml-insights")
        if insights:
            # Model performance overview
            st.subheader("📊 Model Performance Overview")
            col1, col2, col3, col4 = st.columns(4)
            
            with col1:
                st.metric("R² Score", f"{insights['model_performance']['r2_score_mean']:.3f}")
            with col2:
                st.metric("CV Std Dev", f"{insights['model_performance']['r2_score_std']:.3f}")
            with col3:
                st.metric("Model Confidence", f"{(insights['model_performance']['r2_score_mean'] * 100):.1f}%")
            with col4:
                st.metric("Total Predictions", "10,000")
            
            # Feature importance
            if insights['feature_importance']:
                st.subheader("🎯 Feature Importance Analysis")
                importance_df = pd.DataFrame(list(insights['feature_importance'].items()), columns=['Feature', 'Importance'])
                importance_df = importance_df.sort_values('Importance', ascending=True)
                
                fig = px.bar(importance_df, x='Importance', y='Feature', orientation='h', 
                           title="Feature Importance (Higher = More Important)")
                fig.update_layout(height=400)
                st.plotly_chart(fig, use_container_width=True)
        
            # Cross-validation scores
            st.subheader("📈 Cross-Validation Performance")
            cv_scores = insights['model_performance']['cv_scores']
            cv_df = pd.DataFrame({'Fold': range(1, len(cv_scores) + 1), 'R² Score': cv_scores})
            
            fig = px.line(cv_df, x='Fold', y='R² Score', markers=True, 
                         title="Cross-Validation Scores Across Folds")
            fig.add_hline(y=insights['model_performance']['r2_score_mean'], 
                         line_dash="dash", line_color="red",
                         annotation_text=f"Mean: {insights['model_performance']['r2_score_mean']:.3f}")
            st.plotly_chart(fig, use_container_width=True)
        
            # Recommendations
            st.subheader("💡 AI-Powered Recommendations")
            for i, rec in enumerate(insights['recommendations'], 1):
                st.info(f"**{i}.** {rec}")
        
            # Confidence intervals
            st.subheader("📊 Prediction Confidence Analysis")
            ci = insights['confidence_interval']
            
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Mean Prediction", f"{ci['mean_prediction']:.1f} min")
            with col2:
                st.metric("Lower Bound (95%)", f"{ci['lower_bound']:.1f} min")
            with col3:
                st.metric("Upper Bound (95%)", f"{ci['upper_bound']:.1f} min")
        
            # Prediction trends
            st.subheader("📈 Historical Trends Analysis")
            trends = make_api_request("/api/prediction-trends")
            if trends:
                # Hourly trends
                hourly_df = pd.DataFrame(trends['hourly_trends'])
                fig = px.line(hourly_df, x='hour_of_day', y='mean', 
                            title="Average Wait Time by Hour of Day",
                            labels={'hour_of_day': 'Hour of Day', 'mean': 'Average Wait Time (min)'})
                st.plotly_chart(fig, use_container_width=True)
                
                # Daily trends
                daily_df = pd.DataFrame(trends['daily_trends'])
                fig = px.bar(daily_df, x='day_name', y='mean', 
                           title="Average Wait Time by Day of Week",
                           labels={'day_name': 'Day of Week', 'mean': 'Average Wait Time (min)'})
                st.plotly_chart(fig, use_container_width=True)
            
                # Peak hours analysis
                st.subheader("⏰ Peak Hours Analysis")
                peak_hours = trends['peak_hours']
                peak_df = pd.DataFrame(peak_hours)
                
                col1, col2 = st.columns(2)
                with col1:
                    st.write("**Top 3 Peak Hours:**")
                    for i, hour in enumerate(peak_hours, 1):
                        st.write(f"{i}. Hour {hour['hour_of_day']}: {hour['mean']:.1f} min avg wait")
                
                with col2:
                    st.write("**Service Type Performance:**")
                    service_df = pd.DataFrame(trends['service_trends'])
                    for _, service in service_df.iterrows():
                        st.write(f"• {service['service_type']}: {service['mean']:.1f} min avg")
    
        # System optimization suggestions
        st.subheader("⚡ System Optimization Dashboard")
        st.info("Use the optimization tools below to improve queue management efficiency")
    
        with st.expander("🔧 Queue Optimization Tool", expanded=False):
            with st.form("admin_optimization_form"):
                st.write("Enter queue conditions to get optimization suggestions:")
                
                col1, col2 = st.columns(2)
                with col1:
                    opt_day = st.selectbox("Day of Week", ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"], key="admin_opt_day")
                    opt_hour = st.number_input("Hour of Day", min_value=0, max_value=23, value=12, key="admin_opt_hour")
                    opt_queue_length = st.number_input("Queue Length", min_value=0, value=5, key="admin_opt_queue_length")
                with col2:
                    opt_service_time = st.number_input("Service Time (min)", min_value=0.1, value=10.0, step=0.1, key="admin_opt_service_time")
                    opt_counters = st.number_input("Counters Open", min_value=1, value=2, key="admin_opt_counters")
                    opt_staff = st.number_input("Staff Available", min_value=1, value=5, key="admin_opt_staff")
                
                opt_holiday = st.selectbox("Is Holiday", [0, 1], format_func=lambda x: "Yes" if x == 1 else "No", key="admin_opt_holiday")
                
                if st.form_submit_button("Get Optimization Analysis"):
                    opt_data = {
                        "day_name": opt_day,
                        "hour_of_day": opt_hour,
                        "queue_length": opt_queue_length,
                        "avg_service_time": opt_service_time,
                        "num_counters_open": opt_counters,
                        "staff_availability": opt_staff,
                        "is_holiday": opt_holiday
                    }
                    
                    optimization = make_api_request("/api/optimize-queue", method="POST", data=opt_data)
                    if optimization:
                        st.success("🎯 Optimization Analysis Complete!")
                        
                        col1, col2, col3, col4 = st.columns(4)
                        with col1:
                            st.metric("Current Wait", f"{optimization['current_wait']:.1f} min")
                        with col2:
                            st.metric("Optimized Wait", f"{optimization['optimized_wait']:.1f} min")
                        with col3:
                            st.metric("Improvement", f"{optimization['improvement_percent']:.1f}%")
                        with col4:
                            st.metric("Savings", f"{optimization['current_wait'] - optimization['optimized_wait']:.1f} min")
                        
                        st.subheader("💡 Optimization Recommendations")
                        for i, suggestion in enumerate(optimization['suggestions'], 1):
                            st.write(f"**{i}.** {suggestion}")

    elif page == "User Management":
        st.header("👥 User Management")
        st.info("User management features will be implemented in future phases")


def user_dashboard():
    """User dashboard with queue management and insights"""
    st.title("👤 User Dashboard")
    
    # Performance status indicator
    with st.sidebar:
        st.subheader("🚀 Performance Status")
        
        # Simple performance indicators
        if st.session_state.cache_valid:
            st.success("✅ Data Synced")
        else:
            st.warning("⏳ Syncing...")
        
        # Last sync time
        time_diff = datetime.now() - st.session_state.last_sync_time
        st.info(f"Last sync: {time_diff.seconds}s ago")
        
        # Background sync toggle
        sync_enabled = st.checkbox(
            "Background Sync", 
            value=st.session_state.background_sync_enabled
        )
        st.session_state.background_sync_enabled = sync_enabled
        
        # Manual sync button
        if st.button("🔄 Force Sync"):
            background_sync()
            st.success("Sync completed!")
        
        # Advanced settings
        with st.expander("⚙️ Advanced Settings"):
            # Sync interval
            new_interval = st.slider(
                "Sync Interval (seconds)", 
                5, 60, 
                st.session_state.sync_interval
            )
            st.session_state.sync_interval = new_interval
            
            # Error recovery settings
            st.write("**Error Recovery:**")
            st.write(f"Error Count: {st.session_state.error_count}")
            if st.button("Reset Error Count"):
                st.session_state.error_count = 0
                st.session_state.sync_interval = 15  # Reset to default
                st.success("Error count reset!")
            
            # Performance metrics
            st.write("**Performance Metrics:**")
            metrics = st.session_state.performance_metrics
            if metrics['api_response_times']:
                recent_times = [r['response_time'] for r in metrics['api_response_times'][-5:]]
                st.write(f"Recent API times: {[f'{t:.0f}ms' for t in recent_times]}")
            else:
                st.write("No recent API calls")
    
    # Sidebar navigation
    with st.sidebar:
        st.header("Navigation")
        page = st.selectbox("Select Page", ["My Queues", "Join Queue", "History", "Predictions", "Map View", "ML Insights"])
    
    if page == "My Queues":
        st.header("🎯 My Current Queues")
        
        # Add tabs for different queue types
        tab1, tab2 = st.tabs(["🎯 Virtual Queues", "🏢 Real Queues"])
        
        with tab1:
            st.subheader("🎮 My Virtual Queues")
            
            # Get user's virtual queues
            virtual_queues = make_api_request("/api/virtual-queues/my-queues")
            
            if virtual_queues and 'my_queues' in virtual_queues and virtual_queues['my_queues']:
                for queue in virtual_queues['my_queues']:
                    with st.container():
                        col1, col2, col3, col4 = st.columns([2, 1, 1, 1])
                        
                        with col1:
                            st.write(f"**{queue['service_type']} Service**")
                            st.write(f"Queue ID: {queue['queue_id']}")
                        
                        with col2:
                            st.metric("My Position", f"#{queue['position']}")
                            st.write(f"People ahead: {queue['people_ahead']}")
                        
                        with col3:
                            st.metric("Est. Wait Time", f"{queue['estimated_wait']:.1f} min")
                            st.write(f"Total in queue: {queue['queue_length']}")
                        
                        with col4:
                            if st.button("Leave Queue", key=f"leave_virtual_{queue['queue_id']}", type="secondary"):
                                result = make_api_request(f"/api/virtual-queues/{queue['queue_id']}/leave", method="DELETE")
                                if result:
                                    st.success("✅ Successfully left the queue")
                                    st.rerun()
                                else:
                                    st.error("Failed to leave queue")
                            
                            # Get recommendations
                            if st.button("Get Tips", key=f"tips_virtual_{queue['queue_id']}"):
                                recommendations = make_api_request(f"/api/virtual-queues/{queue['queue_id']}/recommendations")
                                if recommendations:
                                    st.info(f"**Current wait: {recommendations['current_wait_time']:.1f} min**")
                                    if recommendations['recommendations']:
                                        st.write("**💡 Recommendations:**")
                                        for rec in recommendations['recommendations']:
                                            st.write(f"• {rec}")
                                    else:
                                        st.write("🚀 You're in the optimal queue!")
                        
                        st.divider()
            else:
                st.info("🎯 You're not in any virtual queues. Join one from the 'Join Queue' page!")
        
        with tab2:
            st.subheader("🏢 My Real Queues")
            
            # Auto-refresh button
        col1, col2 = st.columns([3, 1])
        with col1:
            # Show last sync time
            if st.session_state.cache_valid:
                sync_time = st.session_state.last_sync_time.strftime("%H:%M:%S")
                st.caption(f"✅ Last synced: {sync_time}")
        with col2:
            if st.button("🔄 Sync Now", key="refresh_my_queues"):
                invalidate_cache()
                # Force refresh without full rerun
                user_queues = make_api_request("/api/user-queues")
                if user_queues:
                    st.session_state.user_queues_cache = user_queues
                    st.session_state.cache_valid = True
                    st.session_state.last_sync_time = datetime.now()
                st.success("✅ Synced!")
        
        # Use cached data first, then sync in background
        user_queues = st.session_state.user_queues_cache
        if not user_queues or not st.session_state.cache_valid:
            # Only make API call if cache is empty or invalid
            with st.spinner("🔄 Loading your queues..."):
                api_queues = make_api_request("/api/user-queues")
                if api_queues:
                    user_queues = api_queues
                    st.session_state.user_queues_cache = user_queues
                    st.session_state.cache_valid = True
                    st.session_state.last_sync_time = datetime.now()
        
        if user_queues:
            st.success(f"You are currently in {len(user_queues)} queue(s)")
            
            for queue in user_queues:
                with st.container():
                    col1, col2, col3, col4 = st.columns([2, 1, 1, 1])
                    with col1:
                        st.write(f"**{queue['queue_name']}**")
                        joined_time = queue['joined_at'][:16].replace('T', ' ') if isinstance(queue['joined_at'], str) else str(queue['joined_at'])[:16]
                        st.write(f"Joined: {joined_time}")
                    with col2:
                        # Color-coded position indicator
                        if queue['position'] <= 3:
                            st.success(f"Position: {queue['position']}")
                        elif queue['position'] <= 10:
                            st.warning(f"Position: {queue['position']}")
                        else:
                            st.error(f"Position: {queue['position']}")
                    with col3:
                        st.metric("Est. Wait", f"{queue['estimated_wait_time']:.1f} min")
                    with col4:
                        if st.button("Leave Queue", key=f"leave_{queue['queue_id']}", type="secondary"):
                            # INSTANT optimistic UI update
                            optimistic_leave_queue(queue['queue_id'])
                            
                            # Show immediate success feedback
                            st.success(f"✅ Left {queue['queue_name']} instantly!")
                            
                            # Background sync will handle API call - no blocking
                    
                    # Status indicator
                    if queue['status'] == 'waiting':
                        st.info("⏳ Waiting in queue...")
                    elif queue['status'] == 'called':
                        st.success("📢 You've been called! Please proceed to the counter.")
                    
                    st.divider()
        else:
            st.info("You are not currently in any queues")
            st.write("Visit the 'Join Queue' or 'Map View' pages to find and join available queues.")
    
    elif page == "Join Queue":
        st.header("🎫 Join Queue")
        
        # Add tabs for different queue types
        tab1, tab2 = st.tabs(["🎯 Virtual Queues", "🏢 Real Queues"])
        
        with tab1:
            st.subheader("🎮 Virtual Queue Simulation")
            st.info("🎯 Experience realistic queue scenarios based on 10,000+ historical records")
            
            # Get virtual queues
            virtual_queues = make_api_request("/api/virtual-queues")
            
            if virtual_queues and 'queues' in virtual_queues:
                for queue in virtual_queues['queues']:
                    with st.container():
                        col1, col2, col3, col4, col5 = st.columns([2, 1, 1, 1, 1])
                        
                        with col1:
                            st.write(f"**{queue['service_type']} Service**")
                            st.write(f"Queue ID: {queue['queue_id']}")
                        
                        with col2:
                            st.metric("Current Length", queue['current_length'])
                        
                        with col3:
                            st.metric("Avg Service Time", f"{queue['avg_service_time']:.1f} min")
                        
                        with col4:
                            if queue['current_length'] <= 3:
                                st.success("🟢 Low Traffic")
                            elif queue['current_length'] <= 8:
                                st.warning("🟡 Medium Traffic")
                            else:
                                st.error("🔴 High Traffic")
                        
                        with col5:
                            if st.button(f"Join {queue['service_type']}", key=f"join_virtual_{queue['queue_id']}", type="primary"):
                                # Join virtual queue
                                result = make_api_request(f"/api/virtual-queues/{queue['queue_id']}/join", method="POST")
                                if result:
                                    st.success(f"✅ {result['message']}")
                                    st.info(f"🚀 Position: {result['position']} | Est. wait: {result['estimated_wait_minutes']:.1f} min")
                                    st.balloons()
                                    # Refresh to show updated status
                                    st.rerun()
                                else:
                                    st.error("Failed to join queue. Please try again.")
                        
                        st.write(f"*Counters: {queue['num_counters']} | Staff: {queue['staff_available']}*")
                        st.divider()
            else:
                st.warning("Virtual queues are initializing. Please wait a moment and refresh.")
        
        with tab2:
            st.subheader("🏢 Real Queue Management")
            
            # Get available queues
            queue_status = make_api_request("/api/queues/real-time-status")
            
            if queue_status:
                for queue in queue_status:
                    with st.container():
                        col1, col2, col3, col4, col5 = st.columns([2, 1, 1, 1, 1])
                        
                        with col1:
                            st.write(f"**{queue['queue_name']}**")
                            st.write(f"Service: {queue['service_type']}")
                        
                        with col2:
                            st.metric("Queue Length", queue['current_length'])
                        
                        with col3:
                            st.metric("Est. Wait", f"{queue['estimated_wait_time']:.1f} min")
                        
                        with col4:
                            if queue['current_length'] <= 3:
                                st.success("🟢 Low")
                            elif queue['current_length'] <= 8:
                                st.warning("🟡 Medium")
                            else:
                                st.error("🔴 High")
                        
                        with col5:
                            if queue['status'] == 'Active':
                                if st.button("Join Queue", key=f"join_{queue['queue_id']}", type="primary"):
                                    # INSTANT optimistic UI update
                                    optimistic_join_queue(queue['queue_id'], queue['queue_name'], queue['estimated_wait_time'])
                                    
                                    # Show immediate success feedback
                                    st.success(f"✅ Joined {queue['queue_name']} instantly!")
                                    st.info(f"🚀 Position: 1 | Est. wait: {queue['estimated_wait_time']:.1f} min")
                                    st.balloons()
                                    
                                    # Immediately process the join action
                                    process_pending_actions()
                                    
                                    # Force refresh to show updated data
                                    st.rerun()
                            
                            st.write(f"*Last updated: {queue['last_updated'][:16].replace('T', ' ')}*")
                            st.divider()
                else:
                    st.info("No active queues available at the moment")
            else:
                st.error("Unable to load queue data. Please check your connection.")
    
    elif page == "History":
        st.header("📋 Queue History")
        
        # Note: In a real implementation, this would come from a database
        # For now, we'll show a placeholder with sample data
        st.info("📝 Queue history tracking will be implemented in the next phase.")
        
        # Sample history data for demonstration
        sample_history = [
            {"Queue Name": "Central Bank", "Date": "2024-01-15", "Wait Time": "12 min", "Status": "Completed"},
            {"Queue Name": "Downtown Hospital", "Date": "2024-01-14", "Wait Time": "28 min", "Status": "Completed"},
            {"Queue Name": "City Hall", "Date": "2024-01-13", "Wait Time": "18 min", "Status": "Completed"}
        ]
        
        st.subheader("📊 Sample History Data")
        history_df = pd.DataFrame(sample_history)
        st.dataframe(history_df, use_container_width=True)
        
        # Statistics
        st.subheader("📈 Your Queue Statistics")
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Total Queues Joined", "3")
        with col2:
            st.metric("Average Wait Time", "19.3 min")
        with col3:
            st.metric("Time Saved", "45 min")
    
    elif page == "Predictions":
        st.header("🔮 Wait Time Predictions")
        
        # Advanced prediction form
        with st.form("prediction_form"):
            st.subheader("Advanced Wait Time Prediction")
            
            col1, col2 = st.columns(2)
            with col1:
                day_name = st.selectbox("Day of Week", ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"])
                hour_of_day = st.number_input("Hour of Day", min_value=0, max_value=23, value=12)
                queue_length = st.number_input("Queue Length", min_value=0, value=5)
            with col2:
                avg_service_time = st.number_input("Average Service Time (minutes)", min_value=0.1, value=10.0, step=0.1)
                num_counters_open = st.number_input("Number of Counters Open", min_value=1, value=2)
                staff_availability = st.number_input("Staff Availability", min_value=1, value=5)
            
            col3, col4 = st.columns(2)
            with col3:
                is_holiday = st.selectbox("Is Holiday", [0, 1], format_func=lambda x: "Yes" if x == 1 else "No")
            with col4:
                st.write("")  # Empty space for alignment
            
            if st.form_submit_button("Get Advanced Prediction", use_container_width=True):
                # Make prediction request with advanced features
                prediction_data = {
                    "day_name": day_name,
                    "hour_of_day": hour_of_day,
                    "queue_length": queue_length,
                    "avg_service_time": avg_service_time,
                    "num_counters_open": num_counters_open,
                    "staff_availability": staff_availability,
                    "is_holiday": is_holiday
                }
                
                prediction = make_api_request("/api/predict-wait-time", method="POST", data=prediction_data)
                if prediction:
                    st.success(f"🎯 Predicted wait time: {prediction['predicted_wait_time']} minutes")
                    st.info(f"📊 Confidence: {prediction['confidence']:.1%}")
                    
                    # Show feature impact
                    st.subheader("Feature Analysis")
                    col1, col2, col3 = st.columns(3)
                    with col1:
                        st.metric("Queue Length", queue_length)
                    with col2:
                        st.metric("Service Time", f"{avg_service_time:.1f} min")
                    with col3:
                        st.metric("Counters Open", num_counters_open)
    
    elif page == "Map View":
        st.header("🗺️ Map View - Find Nearby Queues")
        
        try:
            from geopy.distance import geodesic
            import folium
            from streamlit_folium import st_folium
        except ImportError as e:
            st.error(f"Missing required modules: {e}")
            st.info("Please install required packages: pip install geopy folium streamlit-folium")
            return
        
        # Location input
        col1, col2 = st.columns([2, 1])
        with col1:
            st.subheader("📍 Your Location")
            location_method = st.radio("Choose location method:", ["Manual Input", "Detect My Location"])
            
            if location_method == "Manual Input":
                lat = st.number_input("Latitude", value=40.7128, format="%.4f")
                lng = st.number_input("Longitude", value=-74.0060, format="%.4f")
            else:
                st.info("📍 Click 'Detect My Location' to use your device's location")
                
                # Use session state to persist the location
                if 'user_lat' not in st.session_state:
                    st.session_state.user_lat = 40.7128
                if 'user_lng' not in st.session_state:
                    st.session_state.user_lng = -74.0060
                
                if st.button("Detect My Location", key="detect_location"):
                    # For demo purposes, we'll use a sample location
                    st.session_state.user_lat = 40.7128  # Demo location
                    st.session_state.user_lng = -74.0060  # Demo location
                    st.session_state.location_detected = True  # Trigger UI update
                    st.success("📍 Location detected! (Using sample location for demo)")
                
                # Display current location
                st.write(f"**Current Location:** {st.session_state.user_lat:.4f}, {st.session_state.user_lng:.4f}")
                lat = st.session_state.user_lat
                lng = st.session_state.user_lng
        
        with col2:
            st.subheader("🔍 Search Settings")
            radius = st.slider("Search Radius (km)", 1, 20, 5)
            service_filter = st.multiselect("Service Types", ["Banking", "Healthcare", "Government", "Retail"], default=["Banking", "Healthcare", "Government", "Retail"])
        
        # Always show a map, even before searching
        st.subheader("🗺️ Interactive Map")
        
        # Create initial map
        m = folium.Map(
            location=[lat, lng], 
            zoom_start=12,
            tiles='OpenStreetMap',
            width='100%',
            height='100%'
        )
        
        # Add user location marker
        folium.Marker(
            [lat, lng],
            popup=folium.Popup(
                f"""
                <div style="font-family: Arial, sans-serif;">
                    <h3 style="margin: 0; color: #1976d2;">📍 Your Location</h3>
                    <p style="margin: 5px 0;">Lat: {lat:.4f}<br>Lng: {lng:.4f}</p>
                </div>
                """,
                max_width=250
            ),
            icon=folium.Icon(color="blue", icon="user", prefix="fa", icon_size=(20, 20))
        ).add_to(m)
        
        # Add search radius circle
        folium.Circle(
            location=[lat, lng],
            radius=radius * 1000,
            popup=f"Search Radius: {radius} km",
            color="blue",
            fill=False,
            weight=2,
            opacity=0.6
        ).add_to(m)
        
        # Display the initial map
        st_folium(m, width=800, height=400, returned_objects=[])
        
        # Search for nearby queues
        if st.button("🔍 Find Nearby Queues", use_container_width=True):
            # Use real-time queue locations
            nearby_queues_data = make_api_request("/api/queue-locations-realtime")
            
            if nearby_queues_data:
                # Calculate distances and filter by radius
                from geopy.distance import geodesic
                user_location = (lat, lng)
                nearby_queues = []
                
                for queue in nearby_queues_data:
                    queue_location = (queue['latitude'], queue['longitude'])
                    distance = geodesic(user_location, queue_location).kilometers
                    
                    if distance <= radius:
                        queue['distance_km'] = round(distance, 2)
                        nearby_queues.append(queue)
                
                # Sort by distance
                nearby_queues.sort(key=lambda x: x['distance_km'])
            
            if nearby_queues:
                st.success(f"Found {len(nearby_queues)} nearby queues!")
                
                # Create a more Google Maps-like map
                m = folium.Map(
                    location=[lat, lng], 
                    zoom_start=13,
                    tiles='OpenStreetMap',  # Use OpenStreetMap for better styling
                    width='100%',
                    height='100%'
                )
                
                # Add custom CSS and JavaScript for Google Maps-like styling
                m.get_root().html.add_child(folium.Element("""
                <style>
                    .leaflet-container {{
                        font-family: 'Roboto', Arial, sans-serif;
                    }}
                    .custom-popup {{
                        font-family: 'Roboto', Arial, sans-serif;
                        font-size: 14px;
                        min-width: 200px;
                    }}
                </style>
                <script>
                    function joinQueue(queueId) {{
                        alert('Joining queue ' + queueId + '! This would normally redirect to queue management.');
                        // In a real app, this would make an API call to join the queue
                    }}
                </script>
                """))
                
                # Add user location marker with custom styling
                folium.Marker(
                    [lat, lng],
                    popup=folium.Popup(
                        f"""
                        <div class="custom-popup">
                            <h3 style="margin: 0; color: #1976d2;">📍 Your Location</h3>
                            <p style="margin: 5px 0;">Lat: {lat:.4f}<br>Lng: {lng:.4f}</p>
                        </div>
                        """,
                        max_width=250
                    ),
                    icon=folium.Icon(
                        color="blue", 
                        icon="user", 
                        prefix="fa",
                        icon_size=(20, 20)
                    )
                ).add_to(m)
                
                # Add a circle to show search radius
                folium.Circle(
                    location=[lat, lng],
                    radius=radius * 1000,  # Convert km to meters
                    popup=f"Search Radius: {radius} km",
                    color="blue",
                    fill=False,
                    weight=2,
                    opacity=0.6
                ).add_to(m)
                
                # Add queue markers with enhanced styling
                for queue in nearby_queues:
                    if queue['service_type'] in service_filter:
                        # Enhanced color scheme
                        color_map = {
                            "Banking": "#4CAF50",      # Green
                            "Healthcare": "#F44336",   # Red
                            "Government": "#2196F3",   # Blue
                            "Retail": "#FF9800"        # Orange
                        }
                        
                        # Create custom HTML for popup
                        popup_html = f"""
                        <div class="custom-popup">
                            <h3 style="margin: 0; color: {color_map.get(queue['service_type'], '#666')};">
                                {queue['name']}
                            </h3>
                            <div style="margin: 10px 0;">
                                <p style="margin: 5px 0;"><strong>Service:</strong> {queue['service_type']}</p>
                                <p style="margin: 5px 0;"><strong>Queue Length:</strong> {queue['queue_length']} people</p>
                                <p style="margin: 5px 0;"><strong>Wait Time:</strong> {queue['estimated_wait_time']:.1f} minutes</p>
                                <p style="margin: 5px 0;"><strong>Distance:</strong> {queue['distance_km']:.2f} km</p>
                            </div>
                            <div style="margin-top: 10px;">
                                <button onclick="joinQueue({queue['id']})" 
                                        style="background: {color_map.get(queue['service_type'], '#666')}; 
                                               color: white; 
                                               border: none; 
                                               padding: 8px 16px; 
                                               border-radius: 4px; 
                                               cursor: pointer;">
                                    Join Queue
                                </button>
                            </div>
                        </div>
                        """
                        
                        # Add marker with custom icon
                        folium.Marker(
                            [queue['latitude'], queue['longitude']],
                            popup=folium.Popup(popup_html, max_width=300),
                            icon=folium.Icon(
                                color=color_map.get(queue['service_type'], "gray"),
                                icon="building",
                                prefix="fa",
                                icon_size=(15, 15)
                            )
                        ).add_to(m)
                
                # Add a legend
                legend_html = '''
                <div style="position: fixed; 
                            bottom: 50px; left: 50px; width: 150px; height: 120px; 
                            background-color: white; border:2px solid grey; z-index:9999; 
                            font-size:14px; padding: 10px">
                <p><b>Queue Types</b></p>
                <p><i class="fa fa-building" style="color:#4CAF50"></i> Banking</p>
                <p><i class="fa fa-building" style="color:#F44336"></i> Healthcare</p>
                <p><i class="fa fa-building" style="color:#2196F3"></i> Government</p>
                <p><i class="fa fa-building" style="color:#FF9800"></i> Retail</p>
                </div>
                '''
                m.get_root().html.add_child(folium.Element(legend_html))
                
                # Display map with better sizing
                st_folium(m, width=800, height=600, returned_objects=[])
                
                # Display queue list with enhanced styling
                st.subheader("📋 Nearby Queues")
                queue_df = pd.DataFrame(nearby_queues)
                queue_df = queue_df[queue_df['service_type'].isin(service_filter)]
                
                # Sort by distance
                queue_df = queue_df.sort_values('distance_km')
                
                for idx, queue in queue_df.iterrows():
                    with st.container():
                        col1, col2, col3, col4, col5 = st.columns([3, 1, 1, 1, 1])
                        with col1:
                            st.write(f"**{queue['name']}**")
                            st.write(f"📍 {queue['service_type']} • {queue['distance_km']:.2f} km away")
                        with col2:
                            st.metric("Queue Length", queue['queue_length'])
                        with col3:
                            st.metric("Wait Time", f"{queue['estimated_wait_time']:.1f} min")
                        with col4:
                            # Color-coded status
                            if queue['estimated_wait_time'] < 15:
                                st.success("🟢 Low Wait")
                            elif queue['estimated_wait_time'] < 30:
                                st.warning("🟡 Medium Wait")
                            else:
                                st.error("🔴 High Wait")
                        with col5:
                            if st.button("Join Queue", key=f"join_map_{queue['id']}", type="primary"):
                                # Optimistic UI update - instant feedback
                                optimistic_join_queue(queue['id'], queue['name'], queue['estimated_wait_time'])
                                st.success(f"✅ Joined {queue['name']}!")
                                st.info(f"Position: 1 | Est. wait: {queue['estimated_wait_time']:.1f} min")
                                st.balloons()
                                
                                # Background API call
                                result = make_api_request(f"/api/queues/{queue['id']}/join", method="POST")
                                if result:
                                    # Update with real data
                                    st.info(f"Confirmed - Position: {result['position']} | Est. wait: {result['estimated_wait_time']:.1f} min")
                                    invalidate_cache()  # Refresh cache with real data
                                else:
                                    st.error("Failed to join queue. Please try again.")
                        st.divider()
            else:
                st.warning("No nearby queues found. Try expanding your search radius.")
    
    elif page == "ML Insights":
        st.header("🤖 ML Insights & Optimization")
        
        # Get ML insights
        insights = make_api_request("/api/ml-insights")
        if insights:
            st.subheader("📊 Model Performance")
            col1, col2, col3 = st.columns(3)
            
            with col1:
                st.metric("R² Score", f"{insights['model_performance']['r2_score_mean']:.3f}")
            with col2:
                st.metric("CV Std Dev", f"{insights['model_performance']['r2_score_std']:.3f}")
            with col3:
                st.metric("Confidence", f"{(insights['model_performance']['r2_score_mean'] * 100):.1f}%")
            
            # Feature importance
            if insights['feature_importance']:
                st.subheader("🎯 Feature Importance")
                importance_df = pd.DataFrame(list(insights['feature_importance'].items()), columns=['Feature', 'Importance'])
                fig = px.bar(importance_df, x='Feature', y='Importance', title="Feature Importance Analysis")
                st.plotly_chart(fig, use_container_width=True)
            
            # Recommendations
            st.subheader("💡 Recommendations")
            for i, rec in enumerate(insights['recommendations'], 1):
                st.write(f"{i}. {rec}")
            
            # Confidence interval
            st.subheader("📈 Prediction Confidence")
            ci = insights['confidence_interval']
            st.info(f"Mean Prediction: {ci['mean_prediction']:.1f} minutes")
            st.info(f"95% Confidence Interval: {ci['lower_bound']:.1f} - {ci['upper_bound']:.1f} minutes")
        
        # Queue optimization
        st.subheader("⚡ Queue Optimization")
        with st.form("optimization_form"):
            st.write("Enter current queue conditions for optimization suggestions:")
            
            col1, col2 = st.columns(2)
            with col1:
                opt_day = st.selectbox("Day of Week", ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"], key="opt_day")
                opt_hour = st.number_input("Hour of Day", min_value=0, max_value=23, value=12, key="opt_hour")
                opt_queue_length = st.number_input("Queue Length", min_value=0, value=5, key="opt_queue_length")
            with col2:
                opt_service_time = st.number_input("Service Time (min)", min_value=0.1, value=10.0, step=0.1, key="opt_service_time")
                opt_counters = st.number_input("Counters Open", min_value=1, value=2, key="opt_counters")
                opt_staff = st.number_input("Staff Available", min_value=1, value=5, key="opt_staff")
            
            opt_holiday = st.selectbox("Is Holiday", [0, 1], format_func=lambda x: "Yes" if x == 1 else "No", key="opt_holiday")
            
            if st.form_submit_button("Get Optimization Suggestions"):
                opt_data = {
                    "day_name": opt_day,
                    "hour_of_day": opt_hour,
                    "queue_length": opt_queue_length,
                    "avg_service_time": opt_service_time,
                    "num_counters_open": opt_counters,
                    "staff_availability": opt_staff,
                    "is_holiday": opt_holiday
                }
                
                optimization = make_api_request("/api/optimize-queue", method="POST", data=opt_data)
                if optimization:
                    st.success(f"🎯 Optimization Analysis Complete!")
                    
                    col1, col2, col3 = st.columns(3)
                    with col1:
                        st.metric("Current Wait", f"{optimization['current_wait']:.1f} min")
                    with col2:
                        st.metric("Optimized Wait", f"{optimization['optimized_wait']:.1f} min")
                    with col3:
                        st.metric("Improvement", f"{optimization['improvement_percent']:.1f}%")
                    
                    st.subheader("💡 Optimization Suggestions")
                    for i, suggestion in enumerate(optimization['suggestions'], 1):
                        st.write(f"{i}. {suggestion}")
        
        # Prediction trends
        st.subheader("📈 Prediction Trends")
        trends = make_api_request("/api/prediction-trends")
        if trends:
            # Hourly trends
            hourly_df = pd.DataFrame(trends['hourly_trends'])
            fig = px.line(hourly_df, x='hour_of_day', y='mean', title="Average Wait Time by Hour")
            st.plotly_chart(fig, use_container_width=True)
            
            # Daily trends
            daily_df = pd.DataFrame(trends['daily_trends'])
            fig = px.bar(daily_df, x='day_name', y='mean', title="Average Wait Time by Day")
            st.plotly_chart(fig, use_container_width=True)

def logout():
    """Logout user and clear session - No rerun needed"""
    st.session_state.authenticated = False
    st.session_state.user_role = None
    st.session_state.access_token = None
    st.session_state.user_info = None
    st.session_state.logged_out = True  # Trigger UI update
    invalidate_cache()  # Clear all cached data

def main():
    """Main application logic"""
    # Header
    st.markdown("""
    <div style="text-align: center; padding: 1rem 0;">
        <h1 style="color: #1f77b4; margin-bottom: 0;">QueueWise Pro</h1>
        <p style="color: #666; margin-top: 0;">Smart Queue Management System</p>
    </div>
    """, unsafe_allow_html=True)
    
    # Check authentication
    if not st.session_state.authenticated:
        login_page()
    else:
        # User info in sidebar
        with st.sidebar:
            st.write(f"Welcome, {st.session_state.user_info['name']}!")
            st.write(f"Role: {st.session_state.user_role.title()}")
            if st.button("Logout", use_container_width=True):
                logout()
        
        # Route to appropriate dashboard
        if st.session_state.user_role == "admin":
            admin_dashboard()
        else:
            user_dashboard()

if __name__ == "__main__":
    main()
