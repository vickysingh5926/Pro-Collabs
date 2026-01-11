import React, { useState, useEffect, useCallback } from 'react';
import { useAuthStore } from '../../store/authStore';
import { useNotificationStore } from '../../store/notificationStore';
import { X, ExternalLink } from 'lucide-react';
import './NotificationToast.css';

export default function NotificationToast() {
    const [toasts, setToasts] = useState([]);
    const { user } = useAuthStore();
    const addNotification = useNotificationStore((state) => state.addNotification);

    // Connect to WebSocket for notifications
    useEffect(() => {
        if (!user?.id) return;

        const wsUrl = `ws://localhost:8000/ws/promotions/${user.id}`;
        let ws = null;
        let reconnectTimeout = null;

        const connectWebSocket = () => {
            console.log('[Notifications] Connecting to:', wsUrl);
            ws = new WebSocket(wsUrl);

            ws.onopen = () => {
                console.log('[Notifications] ✅ Connected');
            };

            ws.onmessage = (event) => {
                try {
                    const data = JSON.parse(event.data);
                    console.log('[Notifications] 📩 Received:', data);

                    if (data.type === 'notification') {
                        // Save to persistent store
                        const savedNotification = addNotification(data);

                        // Only show toast if not a duplicate
                        if (savedNotification) {
                            // Show as toast for 3 seconds
                            setToasts(prev => [...prev, savedNotification]);

                            // Remove toast after 3 seconds
                            setTimeout(() => {
                                setToasts(prev => prev.filter(t => t.id !== savedNotification.id));
                            }, 3000);
                        }
                    }
                } catch (e) {
                    console.log('[Notifications] Non-JSON message:', event.data);
                }
            };

            ws.onerror = (error) => {
                console.error('[Notifications] ❌ Error:', error);
            };

            ws.onclose = () => {
                console.log('[Notifications] 🔌 Disconnected, reconnecting...');
                reconnectTimeout = setTimeout(connectWebSocket, 3000);
            };
        };

        connectWebSocket();

        return () => {
            if (ws) ws.close();
            if (reconnectTimeout) clearTimeout(reconnectTimeout);
        };
    }, [user?.id, addNotification]);

    const dismissToast = useCallback((id) => {
        setToasts(prev => prev.filter(t => t.id !== id));
    }, []);

    const getNotificationIcon = (type) => {
        switch (type) {
            case 'promotion_request':
                return '📥';
            case 'started':
                return '🚀';
            case 'cancelled':
                return '❌';
            case 'completed':
                return '✅';
            default:
                return '🔔';
        }
    };

    if (toasts.length === 0) return null;

    return (
        <div className="notification-toast-container">
            {toasts.map((toast) => (
                <div
                    key={toast.id}
                    className={`notification-toast ${toast.notification_type}`}
                >
                    <div className="notification-icon">
                        {getNotificationIcon(toast.notification_type)}
                    </div>
                    <div className="notification-content">
                        <div className="notification-title">{toast.title}</div>
                        <div className="notification-message">{toast.message}</div>
                        {toast.data?.content_url && (
                            <a
                                href={toast.data.content_url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="notification-link"
                            >
                                <ExternalLink size={14} /> View Content
                            </a>
                        )}
                    </div>
                    <button
                        className="notification-close"
                        onClick={() => dismissToast(toast.id)}
                    >
                        <X size={16} />
                    </button>
                </div>
            ))}
        </div>
    );
}
