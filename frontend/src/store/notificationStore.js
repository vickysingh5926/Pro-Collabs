import { create } from 'zustand';
import { persist } from 'zustand/middleware';

/**
 * Notification store - persists notifications for the notification section
 */
export const useNotificationStore = create(
    persist(
        (set, get) => ({
            notifications: [],
            unreadCount: 0,

            // Add a new notification
            addNotification: (notification) => {
                const { notifications } = get();
                const now = Date.now();

                // Deduplication check: Check if identical notification exists (created within last 5 seconds)
                const isDuplicate = notifications.some(n =>
                    n.title === notification.title &&
                    n.message === notification.message &&
                    (now - new Date(n.timestamp).getTime() < 5000)
                );

                if (isDuplicate) {
                    console.log('[Store] Duplicate notification ignored:', notification.title);
                    return null;
                }

                const newNotification = {
                    ...notification,
                    id: now,
                    read: false,
                    timestamp: new Date().toISOString()
                };

                set((state) => ({
                    notifications: [newNotification, ...state.notifications].slice(0, 50), // Keep max 50
                    unreadCount: state.unreadCount + 1
                }));

                return newNotification;
            },

            // Mark notification as read
            markAsRead: (id) => {
                set((state) => {
                    const notification = state.notifications.find(n => n.id === id);
                    if (notification && !notification.read) {
                        return {
                            notifications: state.notifications.map(n =>
                                n.id === id ? { ...n, read: true } : n
                            ),
                            unreadCount: Math.max(0, state.unreadCount - 1)
                        };
                    }
                    return state;
                });
            },

            // Mark all as read
            markAllAsRead: () => {
                set((state) => ({
                    notifications: state.notifications.map(n => ({ ...n, read: true })),
                    unreadCount: 0
                }));
            },

            // Delete notification
            deleteNotification: (id) => {
                set((state) => {
                    const notification = state.notifications.find(n => n.id === id);
                    return {
                        notifications: state.notifications.filter(n => n.id !== id),
                        unreadCount: notification && !notification.read
                            ? Math.max(0, state.unreadCount - 1)
                            : state.unreadCount
                    };
                });
            },

            // Clear all notifications
            clearAll: () => {
                set({ notifications: [], unreadCount: 0 });
            }
        }),
        {
            name: 'procollabs-notifications'
        }
    )
);
