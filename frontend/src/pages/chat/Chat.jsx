import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { Search, Send, X, User, MessageCircle, Trash2 } from 'lucide-react';
import api from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import { useChatStore } from '../../store/chatStore';
import './Chat.css';

export default function Chat() {
    const location = useLocation();
    const navigate = useNavigate();
    const [conversations, setConversations] = useState([]);
    const [activeChat, setActiveChat] = useState(null);
    const activeChatRef = useRef(null); // Ref to access active chat in WS callback
    const [messages, setMessages] = useState([]);
    const [newMessage, setNewMessage] = useState('');
    const [searchQuery, setSearchQuery] = useState('');
    const [searchResults, setSearchResults] = useState([]);
    const [isSearching, setIsSearching] = useState(false);
    const [isLoading, setIsLoading] = useState(false);
    const messagesEndRef = useRef(null);
    const { user } = useAuthStore();
    const setUnreadCount = useChatStore((state) => state.setUnreadCount);
    const wsRef = useRef(null);

    // Sync ref with state
    useEffect(() => {
        activeChatRef.current = activeChat;
    }, [activeChat]);

    // Handle navigation from Profile page with startChatWith state
    useEffect(() => {
        if (location.state?.startChatWith) {
            const userToChat = location.state.startChatWith;
            const newChat = {
                id: null,
                other_user: {
                    id: userToChat.id,
                    username: userToChat.username,
                    avatar_url: userToChat.profile_image || userToChat.profile_picture || userToChat.avatar_url
                }
            };
            setActiveChat(newChat);
            setMessages([]);
            // Clear the state to prevent re-triggering
            window.history.replaceState({}, document.title);
        }
    }, [location.state]);

    // Fetch conversations
    const fetchConversations = useCallback(async () => {
        try {
            const response = await api.get('/chat/conversations');
            const convos = response.data || [];
            setConversations(convos);

            // Calculate total unread count
            const totalUnread = convos.reduce((sum, c) => sum + (c.unread_count || 0), 0);
            setUnreadCount(totalUnread);
        } catch (error) {
            console.error('Error fetching conversations:', error);
        }
    }, [setUnreadCount]);

    // Fetch messages for active chat
    const fetchMessages = useCallback(async (chatId) => {
        if (!chatId) return;

        setIsLoading(true);
        try {
            const response = await api.get(`/chat/conversations/${chatId}/messages`);
            setMessages(response.data || []);

            // Mark as read locally and refresh conversations to update unread counts
            fetchConversations();
        } catch (error) {
            console.error('Error fetching messages:', error);
        } finally {
            setIsLoading(false);
        }
    }, [fetchConversations]);

    // Search users
    const searchUsers = useCallback(async (query) => {
        if (!query.trim()) {
            setSearchResults([]);
            return;
        }

        setIsSearching(true);
        try {
            const response = await api.get('/chat/search-users', { params: { q: query } });
            setSearchResults(response.data || []);
        } catch (error) {
            console.error('Error searching users:', error);
        } finally {
            setIsSearching(false);
        }
    }, []);

    // Delete Message
    const handleDeleteMessage = async (messageId) => {
        if (!confirm('Are you sure you want to delete this message? (It will be removed for you only)')) return;
        try {
            await api.delete(`/chat/messages/${messageId}`);
            setMessages(prev => prev.filter(m => m.id !== messageId));
            fetchConversations(); // Update previews
        } catch (error) {
            console.error('Error deleting message:', error);
            alert('Failed to delete message');
        }
    };

    // Delete Chat
    const handleDeleteChat = async () => {
        if (!activeChat?.id) return;
        if (!confirm('Are you sure you want to delete this conversation? It will be cleared for you only.')) return;

        try {
            await api.delete(`/chat/conversations/${activeChat.id}`);
            setActiveChat(null);
            setMessages([]);
            fetchConversations();
        } catch (error) {
            console.error('Error deleting chat:', error);
            alert('Failed to delete conversation');
        }
    };

    // WebSocket connection - Persistent
    useEffect(() => {
        if (!user?.id) return;

        const connectWebSocket = () => {
            // Use dynamic hostname to support network access
            const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
            const host = window.location.hostname;
            const port = '8000'; // Backend port
            const wsUrl = `${protocol}//${host}:${port}/ws/promotions/${user.id}`;

            const ws = new WebSocket(wsUrl);
            wsRef.current = ws;

            ws.onopen = () => {
                console.log('Chat WebSocket Connected');
            };

            ws.onmessage = (event) => {
                try {
                    const data = JSON.parse(event.data);

                    if (data.type === 'new_message') {
                        const currentChatId = activeChatRef.current?.id;

                        // Check if the message belongs to the currently active chat
                        if (currentChatId && data.chat_id === currentChatId) {
                            setMessages(prev => {
                                // Prevent duplicates
                                if (prev.some(m => m.id === data.message.id)) return prev;
                                return [...prev, {
                                    id: data.message.id,
                                    sender_id: data.message.sender_id,
                                    content: data.message.content,
                                    created_at: data.message.created_at,
                                    is_read: false
                                }];
                            });
                        }

                        // Always refresh conversations to update last message preview and unread counts
                        fetchConversations();
                    }
                } catch (e) {
                    // Ignore non-JSON messages
                }
            };

            ws.onerror = (error) => {
                console.error('WebSocket Error:', error);
            };

            ws.onclose = () => {
                console.log('WebSocket Disconnected, retrying...');
                setTimeout(connectWebSocket, 3000);
            };
        };

        connectWebSocket();

        return () => {
            if (wsRef.current) {
                // Remove listeners to prevent memory leaks/zombie reconnections if component unmounts
                wsRef.current.onclose = null;
                wsRef.current.close();
            }
        };
    }, [user?.id, fetchConversations]);

    // Initial load
    useEffect(() => {
        fetchConversations();
    }, [fetchConversations]);

    // Fetch messages when active chat changes
    useEffect(() => {
        if (activeChat?.id) {
            fetchMessages(activeChat.id);
        }
    }, [activeChat?.id, fetchMessages]);

    // Scroll to bottom when messages change
    useEffect(() => {
        messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }, [messages]);

    // Debounce search
    useEffect(() => {
        const timer = setTimeout(() => {
            if (searchQuery) {
                searchUsers(searchQuery);
            } else {
                setSearchResults([]);
            }
        }, 300);
        return () => clearTimeout(timer);
    }, [searchQuery, searchUsers]);

    // Send message
    const handleSendMessage = async () => {
        if (!newMessage.trim() || !activeChat) return;

        const content = newMessage.trim();
        setNewMessage('');

        try {
            const response = await api.post('/chat/messages', {
                content,
                recipient_id: activeChat.other_user.id
            });

            // If this was a temporary chat (no ID), update it with real ID
            if (!activeChat.id) {
                const newChatId = response.data.chat_id;
                setActiveChat(prev => ({ ...prev, id: newChatId }));
                // activeChatRef will be updated by the useEffect hook
            }

            // Add message to list immediately
            setMessages(prev => [...prev, response.data]);

            // Refresh conversations
            fetchConversations();
        } catch (error) {
            console.error('Error sending message:', error);
            setNewMessage(content); // Restore message on error
        }
    };

    // Start chat with a user from search
    const startChatWithUser = async (selectedUser) => {
        setSearchQuery('');
        setSearchResults([]);

        // Check if conversation already exists
        const existingChat = conversations.find(
            c => c.other_user.id === selectedUser.id
        );

        if (existingChat) {
            setActiveChat(existingChat);
        } else {
            // Create a temporary chat object
            setActiveChat({
                id: null,
                other_user: {
                    id: selectedUser.id,
                    username: selectedUser.username,
                    avatar_url: selectedUser.profile_image || selectedUser.avatar_url
                }
            });
            setMessages([]);
        }
    };

    // Handle key press in input
    const handleKeyPress = (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            handleSendMessage();
        }
    };

    const formatTime = (dateString) => {
        const date = new Date(dateString);
        return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    };

    return (
        <div className="chat-page">
            {/* Sidebar - Conversations */}
            <div className="chat-sidebar">
                <div className="chat-sidebar-header">
                    <h2><MessageCircle size={24} /> Messages</h2>
                    {/* Notice removed */}
                </div>

                {/* Search */}
                <div className="user-search">
                    <div className="search-input-wrapper">
                        <Search size={18} />
                        <input
                            type="text"
                            placeholder="Search users to chat..."
                            value={searchQuery}
                            onChange={(e) => setSearchQuery(e.target.value)}
                        />
                        {searchQuery && (
                            <button onClick={() => setSearchQuery('')}>
                                <X size={16} />
                            </button>
                        )}
                    </div>

                    {/* Search Results */}
                    {isSearching ? (
                        <div className="search-results">
                            <div className="search-result-item">Searching...</div>
                        </div>
                    ) : searchResults.length > 0 && (
                        <div className="search-results">
                            {searchResults.map(user => (
                                <div
                                    key={user.id}
                                    className="search-result-item"
                                    onClick={() => startChatWithUser(user)}
                                >
                                    <div className="user-avatar">
                                        {user.profile_image || user.avatar_url ? (
                                            <img src={user.profile_image || user.avatar_url} alt={user.username} />
                                        ) : (
                                            <User size={20} />
                                        )}
                                    </div>
                                    <span>{user.username}</span>
                                </div>
                            ))}
                        </div>
                    )}
                </div>

                {/* Conversation List */}
                <div className="conversation-list">
                    {conversations.length === 0 ? (
                        <div className="no-convos">
                            <p>No conversations yet</p>
                        </div>
                    ) : (
                        conversations.map(chat => (
                            <div
                                key={chat.id}
                                className={`conversation-item ${activeChat?.id === chat.id ? 'active' : ''}`}
                                onClick={() => setActiveChat(chat)}
                            >
                                <div className="user-avatar">
                                    {chat.other_user.avatar_url ? (
                                        <img src={chat.other_user.avatar_url} alt={chat.other_user.username} />
                                    ) : (
                                        <span>{chat.other_user.username.charAt(0).toUpperCase()}</span>
                                    )}
                                </div>
                                <div className="convo-info">
                                    <div className="convo-header">
                                        <h3>{chat.other_user.username}</h3>
                                        {chat.last_message_at && (
                                            <span className="time">{new Date(chat.last_message_at).toLocaleDateString()}</span>
                                        )}
                                    </div>
                                    <div className="last-message">
                                        <span>{chat.last_message_text || 'No messages yet'}</span>
                                        {chat.unread_count > 0 && (
                                            <span className="unread-dot"></span>
                                        )}
                                    </div>
                                </div>
                            </div>
                        ))
                    )}
                </div>
            </div>

            {/* Chat Area */}
            <div className="chat-area">
                {activeChat ? (
                    <>
                        <div className="chat-header">
                            <div className="header-user-info" style={{ display: 'flex', alignItems: 'center', gap: '16px', flex: 1 }}>
                                <div className="user-avatar">
                                    {activeChat.other_user.avatar_url ? (
                                        <img src={activeChat.other_user.avatar_url} alt={activeChat.other_user.username} />
                                    ) : (
                                        <span>{activeChat.other_user.username?.charAt(0).toUpperCase()}</span>
                                    )}
                                </div>
                                <div>
                                    <h3>{activeChat.other_user.username}</h3>
                                    <span className="user-status">Online</span>
                                </div>
                            </div>

                            {/* Delete Chat Button */}
                            {activeChat.id && (
                                <button
                                    className="delete-chat-btn"
                                    onClick={handleDeleteChat}
                                    title="Delete conversation"
                                    style={{
                                        color: 'var(--color-error)',
                                        opacity: 0.7,
                                        padding: '8px',
                                        background: 'transparent'
                                    }}
                                >
                                    <Trash2 size={20} />
                                </button>
                            )}
                        </div>

                        <div className="messages-container">
                            {isLoading ? (
                                <div className="loading-messages">Loading...</div>
                            ) : messages.length === 0 ? (
                                <div className="no-messages">
                                    <p>Start a new conversation with {activeChat.other_user.username}</p>
                                </div>
                            ) : (
                                messages.map((msg, index) => {
                                    const isSent = msg.sender_id === user?.id;
                                    return (
                                        <div
                                            key={msg.id || index}
                                            className={`message ${isSent ? 'sent' : 'received'}`}
                                        >
                                            <div className="message-bubble-group" style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
                                                {isSent && (
                                                    <button
                                                        className="delete-msg-btn"
                                                        onClick={() => handleDeleteMessage(msg.id)}
                                                        title="Delete message"
                                                    >
                                                        <Trash2 size={14} />
                                                    </button>
                                                )}
                                                <div className="message-bubble">
                                                    {msg.content}
                                                    <div className="message-time">
                                                        {formatTime(msg.created_at)}
                                                    </div>
                                                </div>
                                            </div>
                                        </div>
                                    );
                                })
                            )}
                            <div ref={messagesEndRef} />
                        </div>

                        <div className="message-input-container">
                            <div className="input-wrapper">
                                <input
                                    type="text"
                                    placeholder="Type a message..."
                                    value={newMessage}
                                    onChange={(e) => setNewMessage(e.target.value)}
                                    onKeyPress={handleKeyPress}
                                    autoFocus
                                />
                                <button
                                    className="send-btn"
                                    onClick={handleSendMessage}
                                    disabled={!newMessage.trim()}
                                >
                                    <Send size={20} />
                                </button>
                            </div>
                        </div>
                    </>
                ) : (
                    <div className="no-chat-selected">
                        <MessageCircle size={48} />
                        <h3>Your Messages</h3>
                        <p>Select a conversation or search for a user to start chatting</p>
                    </div>
                )}
            </div>
        </div>
    );
}
