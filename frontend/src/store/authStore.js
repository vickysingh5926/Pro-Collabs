import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import api from '../services/api';

export const useAuthStore = create(
    persist(
        (set, get) => ({
            user: null,
            token: null,
            refreshToken: null,
            isAuthenticated: false,
            isLoading: true,

            setAuth: (user, token, refreshToken) => {
                set({
                    user,
                    token,
                    refreshToken,
                    isAuthenticated: !!token,
                    isLoading: false,
                });
            },

            fetchUserProfile: async () => {
                try {
                    const response = await api.get('/users/me');
                    set({ user: response.data });
                    return response.data;
                } catch (error) {
                    console.error('Error fetching user profile:', error);
                    return null;
                }
            },

            login: async (email, password) => {
                try {
                    const response = await api.post('/auth/login', { email, password });
                    const { access_token, refresh_token } = response.data;

                    // Set tokens first
                    set({
                        token: access_token,
                        refreshToken: refresh_token,
                        isAuthenticated: true,
                        isLoading: false,
                    });

                    // Then fetch user profile
                    await get().fetchUserProfile();

                    return { success: true };
                } catch (error) {
                    const message = error.response?.data?.detail || 'Login failed';
                    return {
                        success: false,
                        error: typeof message === 'string' ? message : JSON.stringify(message)
                    };
                }
            },

            register: async (username, email, password) => {
                try {
                    const response = await api.post('/auth/register', {
                        username,
                        email,
                        password
                    });
                    const { access_token, refresh_token } = response.data;

                    // Set tokens first
                    set({
                        token: access_token,
                        refreshToken: refresh_token,
                        isAuthenticated: true,
                        isLoading: false,
                    });

                    // Then fetch user profile
                    await get().fetchUserProfile();

                    return { success: true };
                } catch (error) {
                    console.error('Registration error:', error.response?.data);

                    // Extract error message from various formats
                    let message = 'Registration failed';
                    if (error.response?.data?.detail) {
                        const detail = error.response.data.detail;
                        if (typeof detail === 'string') {
                            message = detail;
                        } else if (Array.isArray(detail)) {
                            // Validation errors come as array
                            message = detail.map(e => e.msg || e.message || e).join(', ');
                        } else if (typeof detail === 'object') {
                            message = detail.message || JSON.stringify(detail);
                        }
                    } else if (error.response?.data?.message) {
                        message = error.response.data.message;
                    } else if (error.message) {
                        message = error.message;
                    }

                    return { success: false, error: message };
                }
            },

            logout: () => {
                // Clear persistent stores to prevent data leakage between users
                try {
                    // We need to import these stores dynamically or access them via window/global checks
                    // But simpler is to assumes they are available since we are in the app ecosystem
                    // Actually, circular imports can be an issue if we import them at top level.
                    // Let's rely on the components to clear, OR better, just clear localStorage keys?

                    // Better approach: We can't easily import stores here due to potential circular deps
                    // so we will emit an event or just clear the specific keys from local storage

                    localStorage.removeItem('procollabs-notifications');
                    localStorage.removeItem('procollabs-chat');

                    // Also reset the state if the stores are listening (which they might not be)
                    // So let's try to reload the page? No, that's jarring.

                    // Best way: dispatch valid window event
                    window.dispatchEvent(new Event('auth:logout'));

                } catch (e) {
                    console.error('Error clearing stores:', e);
                }

                set({
                    user: null,
                    token: null,
                    refreshToken: null,
                    isAuthenticated: false,
                    isLoading: false,
                });

                // Force reload to completely clear all in-memory state
                window.location.href = '/login';
            },

            updateUser: (userData) => {
                set({ user: { ...get().user, ...userData } });
            },

            setLoading: (isLoading) => set({ isLoading }),
        }),
        {
            name: 'auth-storage',
            partialize: (state) => ({
                user: state.user,
                token: state.token,
                refreshToken: state.refreshToken,
                isAuthenticated: state.isAuthenticated,
            }),
        }
    )
);
