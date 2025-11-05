// App.tsx
import { createBrowserRouter, RouterProvider, Navigate } from "react-router-dom";
import LandingPage from "./pages/LandingPage";
import HomePage from "./pages/HomePage";
import VideoPage from "./pages/VideoPage";
import MyPage from "./pages/MyPage";
import HomeLayout from "./layouts/HomeLayout";
import ProtectedRoute from "./routes/ProtectedRoute";

const router = createBrowserRouter([
  { path: "/", element: <LandingPage /> },

  {
    element: <ProtectedRoute />,            // 1) 인증 보호
    children: [
      {
        element: <HomeLayout />,         // 2) 공통 네비/레이아웃
        children: [
          {
            path: "/home",               // 3) 홈 트리
            children: [
              { index: true, element: <HomePage /> },
              { path: "yoga/:poseId", element: <VideoPage /> },
            ],
          },
          { path: "/mypage", element: <MyPage /> }, // 4) /mypage도 같은 레이아웃 사용
        ],
      },
    ],
  },

  { path: "*", element: <Navigate to="/" replace /> },
]);

export default function App() {
  return <RouterProvider router={router} />;
}
