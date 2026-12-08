
/** Browser requests are forwarded to FastAPI. */
const API = process.env.API_URL || "http://localhost:8000";

export default {
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${API}/api/:path*` },
      { source: "/appraisals", destination: `${API}/appraisals` },
      { source: "/estimate", destination: `${API}/estimate` },
    ];
  },
};
