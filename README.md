# QueueWise Pro 📊

A comprehensive queue management system with machine learning-powered wait time predictions, built with FastAPI backend and Streamlit frontend.

## 🚀 Features

### Phase 0 - Project Setup ✅
- Complete project structure with backend and frontend separation
- Environment configuration with `.env` file
- All necessary dependencies in `requirements.txt`
- Sample queue data for testing

### Phase 1 - Authentication & Session Management ✅
- Role-based authentication (Admin/User)
- JWT token-based session management
- Secure login/signup forms
- Session state management in Streamlit

### Phase 2 - Backend API for Dataset & Predictions ✅
- FastAPI backend with CORS configuration
- RESTful API endpoints for queue data
- Machine learning model for wait time predictions
- Secure endpoints with JWT authentication
- Sample data generation and model training

### Phase 3 - User & Admin Dashboards ✅
- **Admin Dashboard:**
  - System overview with key metrics
  - Queue management interface
  - Analytics and visualizations
  - User management (placeholder)
  
- **User Dashboard:**
  - Personal queue information
  - Join queue functionality
  - Queue history tracking
  - Wait time predictions

## 🛠️ Technology Stack

- **Backend:** FastAPI, Python, Pandas, Scikit-learn
- **Frontend:** Streamlit, Plotly
- **Authentication:** JWT, Python-JOSE
- **Data:** CSV, Pickle for model persistence
- **Visualization:** Plotly, Streamlit components

## 📁 Project Structure

```
queuewise_pro/
├── backend/
│   ├── app.py                 # FastAPI backend application
│   ├── data/
│   │   └── queue_data.csv    # Sample queue dataset
│   └── models/
│       └── wait_time_model.pkl # Trained ML model (auto-generated)
├── frontend/
│   └── app.py                 # Streamlit frontend application
├── .env                       # Environment variables
├── requirements.txt           # Python dependencies
└── README.md                  # This file
```

## 🚀 Quick Start

### Prerequisites
- Python 3.8+
- pip package manager

### Installation

1. **Clone the repository:**
   ```bash
   git clone <repository-url>
   cd queuewise_pro
   ```

2. **Create virtual environment:**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment:**
   - Update `.env` file with your configuration
   - Change `SECRET_KEY` for production use
   - Add Google OAuth credentials if needed

### Running the Application

1. **Start the backend API:**
   ```bash
   cd backend
   python app.py
   ```
   The API will be available at `http://localhost:8000`

2. **Start the frontend (in a new terminal):**
   ```bash
   cd frontend
   streamlit run app.py
   ```
   The frontend will be available at `http://localhost:8501`

## 🔐 Authentication

### Demo Accounts
- **Admin:** admin@queuewise.com / admin123
- **User:** user@queuewise.com / user123

### Features
- JWT-based authentication
- Role-based access control
- Session management
- Secure API endpoints

## 📊 API Endpoints

### Public Endpoints
- `GET /` - API health check
- `GET /health` - Detailed health status

### Authenticated Endpoints
- `GET /api/sample-data` - Get sample queue data
- `POST /api/predict-wait-time` - Predict wait time for a queue
- `GET /api/queue-stats` - Get queue statistics

## 🤖 Machine Learning

The system includes a Random Forest Regressor model that predicts wait times based on:
- Current queue position
- Service type
- Historical data patterns

The model is automatically trained on startup if no pre-trained model exists.

## 📈 Dashboard Features

### Admin Dashboard
- **Overview:** System metrics and service type distribution
- **Queue Management:** Add, view, and manage queues
- **Analytics:** Wait time distributions and trends
- **User Management:** User administration (placeholder)

### User Dashboard
- **My Queues:** Current queue positions and wait times
- **Join Queue:** Browse and join available queues
- **History:** Past queue interactions
- **Predictions:** ML-powered wait time predictions

## 🔧 Configuration

### Environment Variables
- `SECRET_KEY`: JWT secret key
- `ALGORITHM`: JWT algorithm (default: HS256)
- `ACCESS_TOKEN_EXPIRE_MINUTES`: Token expiration time
- `API_BASE_URL`: Backend API URL
- `FRONTEND_URL`: Frontend URL
- `MODEL_PATH`: ML model file path
- `DATA_PATH`: Queue data CSV path

## 🚧 Future Enhancements

- Google OAuth integration
- Real-time queue updates
- Push notifications
- Advanced analytics
- Mobile app support
- Database integration
- Queue optimization algorithms

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Submit a pull request

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details.

## 🆘 Support

For support and questions, please open an issue in the repository or contact the development team.

---

**QueueWise Pro** - Making queue management smarter, one prediction at a time! 🎯
