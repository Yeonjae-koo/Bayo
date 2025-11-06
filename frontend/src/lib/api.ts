import axios from "axios";
const API_URL = import.meta.env.VITE_API_BASE_URL;

export const api = axios.create({
  baseURL: `${API_URL}/api`,  // 모든 요청은 /api 하위로 자동 연결
  timeout: 10000,             // 네트워크 안정성
});