import { create } from "zustand";
import type { User } from "../types";

interface AuthState {
  user: User | null;
  token: string | null;
  refreshToken: string | null;
  setSession: (token: string, refreshToken: string, user: User) => void;
  logout: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  user: JSON.parse(localStorage.getItem("aqualens-user") || "null") as User | null,
  token: localStorage.getItem("aqualens-token"),
  refreshToken: localStorage.getItem("aqualens-refresh"),
  setSession: (token, refreshToken, user) => {
    localStorage.setItem("aqualens-token", token);
    localStorage.setItem("aqualens-refresh", refreshToken);
    localStorage.setItem("aqualens-user", JSON.stringify(user));
    set({ token, refreshToken, user });
  },
  logout: () => {
    localStorage.removeItem("aqualens-token");
    localStorage.removeItem("aqualens-refresh");
    localStorage.removeItem("aqualens-user");
    set({ token: null, refreshToken: null, user: null });
  },
}));
