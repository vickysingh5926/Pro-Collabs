import { create } from 'zustand';
import { persist } from 'zustand/middleware';

/**
 * Chat store - tracks unread message count
 */
export const useChatStore = create(
    persist(
        (set, get) => ({
            unreadCount: 0,

            // Set unread count (called when fetching conversations)
            setUnreadCount: (count) => {
                set({ unreadCount: count });
            },

            // Increment unread count (called when new message received)
            incrementUnread: () => {
                set((state) => ({ unreadCount: state.unreadCount + 1 }));
            },

            // Clear unread count (called when viewing chat)
            clearUnread: () => {
                set({ unreadCount: 0 });
            }
        }),
        {
            name: 'procollabs-chat'
        }
    )
);
