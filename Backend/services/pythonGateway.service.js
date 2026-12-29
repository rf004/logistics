const ApiError = require('../utils/ApiError');

const PYTHON_SERVICE_URL = (process.env.PYTHON_SERVICE_URL || 'http://localhost:8000').replace(/\/$/, '');
const INTERNAL_API_KEY =
  process.env.INTERNAL_SERVICE_API_KEY || 'dev-internal-service-key-change-in-production';

class PythonGatewayService {
  async request(path, { method = 'GET', body = null, timeoutMs = 30000 } = {}) {
    const url = `${PYTHON_SERVICE_URL}${path}`;
    const headers = {
      'X-Internal-API-Key': INTERNAL_API_KEY,
    };

    const options = {
      method,
      headers,
      signal: AbortSignal.timeout(timeoutMs),
    };

    if (body !== null) {
      if (body instanceof FormData) {
        options.body = body;
      } else {
        headers['Content-Type'] = 'application/json';
        options.body = JSON.stringify(body);
      }
    }

    let response;
    try {
      response = await fetch(url, options);
    } catch (err) {
      if (err.name === 'TimeoutError' || err.name === 'AbortError') {
        throw new ApiError(504, `Python AI/ETL service timed out on ${path}`);
      }
      throw new ApiError(
        503,
        `Python AI/ETL service is unreachable at ${PYTHON_SERVICE_URL}. Please ensure PythonServices is running.`
      );
    }

    const contentType = response.headers.get('content-type') || '';
    if (contentType.includes('text/csv')) {
      const text = await response.text();
      return { isCsv: true, text, status: response.status };
    }

    let data;
    try {
      data = await response.json();
    } catch {
      throw new ApiError(response.status || 502, 'Invalid JSON response from Python service');
    }

    if (!response.ok) {
      throw new ApiError(
        response.status,
        data?.detail || data?.message || 'Python service request failed'
      );
    }

    return data;
  }
}

module.exports = new PythonGatewayService();
