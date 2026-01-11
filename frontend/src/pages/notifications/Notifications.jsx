import React from 'react';
import { useNotificationStore } from '../../store/notificationStore';
import { Bell, Trash2, Check, ExternalLink, X } from 'lucide-react';
import './Notifications.css';

export default function Notifications() {
    const notifications = useNotificationStore((state) => state.notifications);
    const unreadCount = useNotificationStore((state) => state.unreadCount);
    const markAsRead = useNotificationStore((state) => state.markAsRead);
    const markAllAsRead = useNotificationStore((state) => state.markAllAsRead);
    const deleteNotification = useNotificationStore((state) => state.deleteNotification);
    const clearAll = useNotificationStore((state) => state.clearAll);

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

    const formatTime = (timestamp) => {
        const date = new Date(timestamp);
        const now = new Date();
        const diff = now - date;

        if (diff < 60000) return 'Just now';
        if (diff < 3600000) return `${Math.floor(diff / 60000)}m ago`;
        if (diff < 86400000) return `${Math.floor(diff / 3600000)}h ago`;
        return date.toLocaleDateString();
    };

    return (
        <div className="notifications-page">
            <div className="page-header">
                <div className="header-left">
                    <h1><Bell size={28} /> Notifications</h1>
                    {unreadCount > 0 && (
                        <span className="unread-badge">{unreadCount} unread</span>
                    )}
                </div>
                <div className="header-actions">
                    {unreadCount > 0 && (
                        <button className="btn btn-secondary" onClick={markAllAsRead}>
                            <Check size={16} /> Mark all read
                        </button>
                    )}
                    {notifications.length > 0 && (
                        <button className="btn btn-danger" onClick={() => {
                            if (confirm('Clear all notifications?')) clearAll();
                        }}>
                            <Trash2 size={16} /> Clear all
                        </button>
                    )}
                </div>
            </div>

            <div className="notifications-list">
                {notifications.length === 0 ? (
                    <div className="empty-state">
                        <Bell size={64} />
                        <h3>No notifications yet</h3>
                        <p>You'll see notifications here when someone interacts with your promotions</p>
                    </div>
                ) : (
                    notifications.map((notification) => (
                        <div
                            key={notification.id}
                            className={`notification-item ${notification.read ? 'read' : 'unread'} ${notification.notification_type}`}
                            onClick={() => markAsRead(notification.id)}
                        >
                            <div className="notification-icon">
                                {getNotificationIcon(notification.notification_type)}
                            </div>
                            <div className="notification-content">
                                <div className="notification-header">
                                    <span className="notification-title">{notification.title}</span>
                                    <span className="notification-time">{formatTime(notification.timestamp)}</span>
                                </div>
                                <p className="notification-message">{notification.message}</p>

                                {notification.data?.content_url && (
                                    <a
                                        href={notification.data.content_url}
                                        target="_blank"
                                        rel="noopener noreferrer"
                                        className="notification-link"
                                        onClick={(e) => e.stopPropagation()}
                                    >
                                        <ExternalLink size={14} /> View Content
                                    </a>
                                )}
                                {notification.data?.promotion_url && (
                                    <a
                                        href={notification.data.promotion_url}
                                        target="_blank"
                                        rel="noopener noreferrer"
                                        className="notification-link"
                                        onClick={(e) => e.stopPropagation()}
                                    >
                                        <ExternalLink size={14} /> View Promotion
                                    </a>
                                )}
                            </div>
                            <button
                                className="delete-btn"
                                onClick={(e) => {
                                    e.stopPropagation();
                                    deleteNotification(notification.id);
                                }}
                            >
                                <X size={16} />
                            </button>
                        </div>
                    ))
                )}
            </div>
        </div>
    );
}
