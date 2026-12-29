"""Run the Flask development server locally."""
from app import app
import os
import config

if __name__ == '__main__':
    app.run(
        debug=config.DEBUG,
        host='0.0.0.0',
        port=int(os.environ.get('PORT', 5000)),
    )