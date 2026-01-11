import React, { useState, useEffect, useRef, useCallback } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Plus, Search, Instagram, Youtube, Twitter, Check, X, ExternalLink, Play, Clock, User, DollarSign, Send, Loader2, AlertCircle } from 'lucide-react';
import api from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import './Promotions.css';


const PLATFORMS = {
    instagram: { icon: Instagram, color: '#E4405F', label: 'Instagram' },
    twitter: { icon: Twitter, color: '#1DA1F2', label: 'Twitter' },
    // youtube: { icon: Youtube, color: '#FF0000', label: 'YouTube' }, // Keeping internal for now
};

export default function Promotions() {
    const navigate = useNavigate();
    const [selectedPlatform, setSelectedPlatform] = useState('instagram'); // New Top-Level State
    const [twitterActionType, setTwitterActionType] = useState('Direct Tweet Promotion'); // Twitter specific action
    const [activeTab, setActiveTab] = useState('available');
    const [promotions, setPromotions] = useState([]);
    const [isLoading, setIsLoading] = useState(true);

    // My Requests form state
    const [newRequest, setNewRequest] = useState({
        contentUrl: '',
        niche: '',
        amount: '',
    });
    const [matchingPromoters, setMatchingPromoters] = useState([]);
    const [selectedPromoters, setSelectedPromoters] = useState([]);
    const [isSearchingPromoters, setIsSearchingPromoters] = useState(false);
    const [isSendingDemand, setIsSendingDemand] = useState(false);

    // My Tasks state - track link per promotion
    const [promotionLinks, setPromotionLinks] = useState({});

    // Get current user for WebSocket
    const { user } = useAuthStore();

    // Ref to track WebSocket and latest fetch function
    const wsRef = useRef(null);
    const fetchPromotionsRef = useRef(null);

    const fetchPromotions = useCallback(async () => {
        setIsLoading(true);
        try {
            let endpoint = '/promotions/available';
            let params = { platform: selectedPlatform };
            let dataKey = 'promotions';

            if (activeTab === 'my_requests') {
                endpoint = '/promotions/my-requests';
                params = {};
                dataKey = 'requests';
            } else if (activeTab === 'my_tasks') {
                endpoint = '/promotions/my-tasks';
                params = {};
                dataKey = 'tasks';
            }

            const response = await api.get(endpoint, { params });
            setPromotions(response.data[dataKey] || response.data.promotions || []);
        } catch (error) {
            console.error('Error fetching promotions:', error);
            setPromotions([]);
        } finally {
            setIsLoading(false);
        }
    }, [activeTab, selectedPlatform]);

    // Keep ref updated
    useEffect(() => {
        fetchPromotionsRef.current = fetchPromotions;
    }, [fetchPromotions]);

    // Connect to WebSocket for real-time updates
    useEffect(() => {
        if (!user?.id) return;

        const connectWebSocket = () => {
            // Use dynamic hostname to support network access
            const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
            const host = window.location.hostname;
            const port = '8000'; // Backend port
            const wsUrl = `${protocol}//${host}:${port}/ws/promotions/${user.id}`;
            console.log('[WS] Connecting to:', wsUrl);

            const ws = new WebSocket(wsUrl);
            wsRef.current = ws;

            ws.onopen = () => {
                console.log('[WS] ✅ Connected to promotion updates');
            };

            ws.onmessage = (event) => {
                try {
                    const data = JSON.parse(event.data);
                    console.log('[WS] 📩 Received:', data);

                    // Refresh promotions on any update or notification
                    if (data.type === 'promotion_updated' || data.type === 'notification') {
                        if (fetchPromotionsRef.current) {
                            fetchPromotionsRef.current();
                        }
                    }
                } catch (e) {
                    console.log('[WS] Message:', event.data);
                }
            };

            ws.onclose = () => {
                console.log('[WS] ❌ Disconnected. Reconnecting...');
                setTimeout(connectWebSocket, 3000);
            };
        };

        connectWebSocket();

        return () => {
            if (wsRef.current) wsRef.current.close();
        };
    }, [user?.id]);

    // Initial Fetch
    useEffect(() => {
        fetchPromotions();
    }, [fetchPromotions]);


    // --- Actions ---

    const handleCreateRequest = async (e) => {
        e.preventDefault();

        if (selectedPromoters.length === 0) {
            alert('Please select at least one promoter');
            return;
        }

        // Validate URL based on selected platform
        if (selectedPlatform === 'instagram') {
            const isInstagram = /^https?:\/\/(www\.)?(instagram\.com|instagr\.am)\/.*/i.test(newRequest.contentUrl);
            if (!isInstagram) {
                alert('Invalid Instagram URL. Link must contain instagram.com');
                return;
            }
        } else if (selectedPlatform === 'twitter') {
            const isTwitter = /^https?:\/\/(www\.)?(twitter\.com|x\.com)\/.*/i.test(newRequest.contentUrl);
            if (!isTwitter) {
                alert('Invalid Twitter URL. Link must contain twitter.com or x.com');
                return;
            }
        }

        setIsSendingDemand(true);
        try {
            // Use send-demand endpoint which handles escrow and notifications
            const promoterIds = selectedPromoters.map(p => p.id).join(',');

            await api.post('/promotions/send-demand', null, {
                params: {
                    content_url: newRequest.contentUrl,
                    niche: newRequest.niche.toLowerCase(),
                    budget: parseFloat(newRequest.amount),
                    promoter_ids: promoterIds,
                    platform: selectedPlatform
                }
            });

            // Reset form
            setNewRequest({ contentUrl: '', niche: '', amount: '' });
            setSelectedPromoters([]);
            setMatchingPromoters([]);

            // Refresh list (switch to my requests to see it)
            setActiveTab('my_requests');
            fetchPromotions();

            alert('Promotion request sent successfully!');
        } catch (error) {
            console.error('Error sending promotion request:', error);
            alert(error.response?.data?.detail || 'Failed to send promotion request');
        } finally {
            setIsSendingDemand(false);
        }
    };

    // Search Promoters - NO FILTERING, just get all registered users except self
    const fetchAllPromoters = async () => {
        setIsSearchingPromoters(true);
        try {
            // Use the new endpoint that returns ALL users except current user
            const response = await api.get('/promotions/check-promoters');
            setMatchingPromoters(response.data.users || []);
        } catch (error) {
            console.error('Error fetching promoters:', error);
            setMatchingPromoters([]);
        } finally {
            setIsSearchingPromoters(false);
        }
    };

    // Don't auto-load promoters - wait for user to click Check



    const handleAcceptPromotion = async (promotionId) => {
        if (!confirm('Are you sure you want to accept this promotion?')) return;
        try {
            await api.post(`/promotions/${promotionId}/accept`);
            fetchPromotions();
        } catch (error) {
            alert(error.response?.data?.detail || 'Failed to accept promotion');
        }
    };

    const handleStartPromotion = async (promotionId) => {
        const promotionUrl = promotionLinks[promotionId];
        if (!promotionUrl) {
            alert('Please enter the promotion link first');
            return;
        }

        try {
            await api.post(`/promotions/${promotionId}/start`, {
                promotion_url: promotionUrl
            });
            fetchPromotions();
            alert('Promotion started! Requester has been notified.');
        } catch (error) {
            alert(error.response?.data?.detail || 'Failed to start promotion');
        }
    };

    const handleSubmitProof = async (promotionId) => {
        const link = promotionLinks[promotionId];
        if (!link) return alert('Please enter the proof link');

        try {
            await api.post(`/promotions/${promotionId}/submit`, { proof_url: link });
            fetchPromotions();
        } catch (error) {
            alert(error.response?.data?.detail || 'Failed to submit proof');
        }
    };

    const handleVerifyCompletion = async (promotionId) => {
        try {
            await api.post(`/promotions/${promotionId}/verify`);
            fetchPromotions();
        } catch (error) {
            alert(error.response?.data?.detail || 'Failed to verify completion');
        }
    };

    const handleCancelPromotion = async (promotionId) => {
        if (!confirm('Are you sure you want to cancel this promotion? Payment will be settled based on time elapsed.')) {
            return;
        }

        try {
            const response = await api.post(`/promotions/${promotionId}/cancel`, { reason: 'Cancelled by user' });
            const data = response.data;

            // Show the settlement info
            alert(`Promotion cancelled!\n\nRefund to requester: ₹${data.refund_amount || 0}\nPayment to promoter: ₹${data.promoter_payout || 0}`);

            fetchPromotions();
        } catch (error) {
            alert(error.response?.data?.detail || 'Failed to cancel promotion');
        }
    };


    return (
        <div className="promotions-page">
            <div className="page-header">
                <div>
                    <h1>Promotion Center</h1>
                    <p>Manage your campaigns and earning tasks</p>
                </div>
                <button
                    className="btn btn-primary"
                    onClick={() => {
                        setActiveTab('my_requests');
                    }}
                >
                    <Plus size={20} /> New Campaign
                </button>
            </div>

            {/* Platform Toggle */}
            <div className="platform-toggle-container">
                {Object.entries(PLATFORMS).map(([key, { icon: Icon, label }]) => (
                    <button
                        key={key}
                        className={`platform-toggle-btn ${selectedPlatform === key ? 'active' : ''}`}
                        onClick={() => setSelectedPlatform(key)}
                    >
                        <Icon size={20} />
                        <span>{label} Promotion</span>
                    </button>
                ))}
            </div>

            {/* Existing Tabs */}
            <div className="tabs">
                <button
                    className={`tab ${activeTab === 'available' ? 'active' : ''}`}
                    onClick={() => setActiveTab('available')}
                >
                    Available Promos
                </button>
                <button
                    className={`tab ${activeTab === 'my_requests' ? 'active' : ''}`}
                    onClick={() => setActiveTab('my_requests')}
                >
                    My Requests
                </button>
                <button
                    className={`tab ${activeTab === 'my_tasks' ? 'active' : ''}`}
                    onClick={() => setActiveTab('my_tasks')}
                >
                    My Tasks
                </button>
            </div>

            {/* Content Area */}
            <div className="tab-content">
                {isLoading ? (
                    <div className="loading-state">
                        <Loader2 className="animate-spin" size={32} />
                    </div>
                ) : (
                    <>
                        {/* AVAILABLE PROMOTIONS */}
                        {activeTab === 'available' && (
                            <div className="promotions-grid">
                                {promotions.length === 0 ? (
                                    <div className="empty-state">
                                        <div className="empty-icon-bg">
                                            {selectedPlatform === 'instagram' ? <Instagram size={40} /> : <Twitter size={40} />}
                                        </div>
                                        <h3>No {selectedPlatform} promotions available</h3>
                                        <p>Be the first to create one!</p>
                                    </div>
                                ) : (
                                    promotions.map(promo => (
                                        <div key={promo.id} className="promo-card">
                                            <div className="promo-header">
                                                <div className="platform-badge" data-platform={promo.platform}>
                                                    {promo.platform === 'instagram' && <Instagram size={14} />}
                                                    {promo.platform === 'twitter' && <Twitter size={14} />}
                                                    {promo.platform === 'youtube' && <Youtube size={14} />}
                                                    <span>{promo.platform}</span>
                                                </div>
                                                <span className="niche-badge">{promo.niche}</span>
                                            </div>
                                            <h3>{promo.title}</h3>
                                            <p className="description">{promo.description}</p>
                                            {/* Show content type if it's twitter specific */}
                                            {promo.platform === 'twitter' && (
                                                <div className="twitter-type-badge">
                                                    {promo.content_type}
                                                </div>
                                            )}
                                            <div className="promo-meta">
                                                <div className="budget">
                                                    <DollarSign size={16} />
                                                    <span>₹{promo.budget}</span>
                                                </div>
                                                <div className="duration">
                                                    <Clock size={16} />
                                                    <span>{promo.duration_hours}h</span>
                                                </div>
                                            </div>
                                            <button
                                                className="btn btn-outline"
                                                onClick={() => handleAcceptPromotion(promo.id)}
                                            >
                                                Accept Request
                                            </button>
                                        </div>
                                    ))
                                )}
                            </div>
                        )}

                        {/* MY REQUESTS */}
                        {activeTab === 'my_requests' && (
                            <div className="requests-view">
                                {/* Create New Request Form */}
                                <div className="create-request-card">
                                    <h3>Create New {selectedPlatform === 'instagram' ? 'Instagram' : 'Twitter'} Promotion</h3>
                                    <form onSubmit={handleCreateRequest}>

                                        {/* Twitter Action Dropdown */}
                                        {selectedPlatform === 'twitter' && (
                                            <div className="form-group">
                                                <label>Promotion Type</label>
                                                <div className="select-wrapper">
                                                    <select
                                                        value={twitterActionType}
                                                        onChange={(e) => setTwitterActionType(e.target.value)}
                                                        className="form-select"
                                                    >
                                                        <option value="Direct Tweet Promotion">Direct Tweet Promotion</option>
                                                        <option value="Retweet Promotion">Retweet Promotion</option>
                                                        <option value="Quote Tweet Promotion">Quote Tweet Promotion</option>
                                                        <option value="Thread Mention Promotion">Thread Mention Promotion</option>
                                                    </select>
                                                </div>
                                            </div>
                                        )}

                                        <div className="form-group">
                                            <label>Content URL</label>
                                            <div className="input-with-icon">
                                                <ExternalLink size={18} />
                                                <input
                                                    type="url"
                                                    placeholder={`Link to your ${selectedPlatform} post...`}
                                                    required
                                                    value={newRequest.contentUrl}
                                                    onChange={e => setNewRequest({ ...newRequest, contentUrl: e.target.value })}
                                                />
                                            </div>
                                        </div>

                                        <div className="form-row">
                                            <div className="form-group">
                                                <label>Niche / Category</label>
                                                <div className="input-with-icon">
                                                    <Search size={18} />
                                                    <input
                                                        type="text"
                                                        placeholder="e.g. tech, fashion"
                                                        required
                                                        value={newRequest.niche}
                                                        onChange={e => {
                                                            setNewRequest({ ...newRequest, niche: e.target.value });
                                                        }}
                                                    />

                                                </div>
                                            </div>
                                            <div className="form-group">
                                                <label>Budget (₹)</label>
                                                <div className="input-with-icon">
                                                    <DollarSign size={18} />
                                                    <input
                                                        type="number"
                                                        placeholder="500"
                                                        required
                                                        min="100"
                                                        value={newRequest.amount}
                                                        onChange={e => setNewRequest({ ...newRequest, amount: e.target.value })}
                                                    />
                                                </div>
                                            </div>
                                        </div>

                                        {/* Promoter Selection - Simple Check to see all users */}
                                        <div className="promoter-selection">
                                            <label>Select Promoters</label>

                                            <button
                                                type="button"
                                                className="btn btn-outline"
                                                style={{ width: '100%', marginBottom: '15px' }}
                                                onClick={fetchAllPromoters}
                                                disabled={isSearchingPromoters}
                                            >
                                                {isSearchingPromoters ? (
                                                    <><Loader2 size={16} className="animate-spin" /> Loading...</>
                                                ) : (
                                                    <><Search size={16} /> Check</>
                                                )}
                                            </button>

                                            {matchingPromoters.length > 0 ? (
                                                <div className="promoter-list">
                                                    {matchingPromoters.map(p => (
                                                        <div
                                                            key={p.id}
                                                            className={`promoter-item ${selectedPromoters.find(x => x.id === p.id) ? 'selected' : ''}`}
                                                            onClick={() => {
                                                                if (selectedPromoters.find(x => x.id === p.id)) {
                                                                    setSelectedPromoters(prev => prev.filter(x => x.id !== p.id));
                                                                } else {
                                                                    setSelectedPromoters(prev => [...prev, p]);
                                                                }
                                                            }}
                                                        >
                                                            {p.profile_image ? (
                                                                <img src={p.profile_image} alt={p.username} />
                                                            ) : (
                                                                <div className="avatar-placeholder">{p.username[0]?.toUpperCase()}</div>
                                                            )}
                                                            <span>{p.username}</span>
                                                            {selectedPromoters.find(x => x.id === p.id) && <Check size={14} className="check-icon" />}
                                                        </div>
                                                    ))}
                                                </div>
                                            ) : (
                                                <p className="no-promoters-msg" style={{ color: '#888', fontStyle: 'italic', marginTop: '10px' }}>
                                                    Click "Check" to see available promoters
                                                </p>
                                            )}
                                        </div>

                                        <button
                                            type="submit"
                                            className="btn btn-primary"
                                            disabled={isSendingDemand || selectedPromoters.length === 0}
                                            style={{ opacity: selectedPromoters.length === 0 ? 0.7 : 1 }}
                                        >
                                            {isSendingDemand ? 'Sending...' : `Send Demand (${selectedPromoters.length} selected)`}
                                        </button>
                                    </form>
                                </div>

                                {/* List of My Requests */}
                                <div className="my-requests-list">
                                    <h3>My Requests</h3>
                                    {promotions.length === 0 ? (
                                        <p className="no-data">No requests yet. Create one above!</p>
                                    ) : (
                                        promotions.map(promo => (
                                            <div key={promo.id} className="request-item-card">
                                                <div className="request-header">
                                                    <h4>Promotion Request</h4>
                                                    <span className={`status-badge ${promo.request_status || promo.status}`}>
                                                        {promo.request_status === 'not_accepted' ? 'Not Accepted' :
                                                            promo.request_status === 'not_started' ? 'Not Started' :
                                                                promo.request_status === 'started' ? 'Started' :
                                                                    promo.request_status === 'completed' ? 'Completed' :
                                                                        promo.request_status === 'cancelled' ? 'Cancelled' : promo.status}
                                                    </span>
                                                </div>

                                                <div className="request-details">
                                                    <div className="request-info-row">
                                                        <ExternalLink size={16} />
                                                        <span>Content: </span>
                                                        <a href={promo.content_url} target="_blank" rel="noopener noreferrer">
                                                            {promo.content_url?.substring(0, 40)}...
                                                        </a>
                                                    </div>
                                                    <div className="request-info-row">
                                                        <DollarSign size={16} />
                                                        <span>Budget: ₹{promo.budget}</span>
                                                    </div>
                                                    {promo.promoter_username && (
                                                        <div className="request-info-row">
                                                            <User size={16} />
                                                            <span>Promoter: @{promo.promoter_username}</span>
                                                        </div>
                                                    )}
                                                    {promo.promotion_url && (
                                                        <div className="request-info-row">
                                                            <ExternalLink size={16} />
                                                            <span>Promotion link: </span>
                                                            <a href={promo.promotion_url} target="_blank" rel="noopener noreferrer">
                                                                {promo.promotion_url?.substring(0, 40)}...
                                                            </a>
                                                        </div>
                                                    )}
                                                </div>

                                                {/* Cancel button for started promotions */}
                                                {(promo.request_status === 'started' || promo.status === 'in_progress') && (
                                                    <button
                                                        className="btn btn-danger"
                                                        onClick={() => handleCancelPromotion(promo.id)}
                                                        style={{ marginTop: '12px', width: '100%' }}
                                                    >
                                                        <X size={16} /> Cancel Promotion
                                                    </button>
                                                )}
                                            </div>
                                        ))
                                    )}
                                </div>
                            </div>
                        )}

                        {/* MY TASKS (Promoter View) */}
                        {activeTab === 'my_tasks' && (
                            <div className="tasks-list">
                                {promotions.length === 0 ? (
                                    <div className="empty-state">
                                        <h3>No active tasks</h3>
                                        <p>Check 'Available Promos' to find work!</p>
                                    </div>
                                ) : (
                                    promotions.map(task => (
                                        <div key={task.id} className="task-card">
                                            <div className="task-header">
                                                <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                                                    {/* NEW Badge for not_started tasks */}
                                                    {task.task_status === 'not_started' && (
                                                        <span className="new-badge">NEW</span>
                                                    )}
                                                    <h4>Promotion Task</h4>
                                                </div>
                                                <span className={`status-badge ${task.task_status || task.status}`}>
                                                    {task.task_status === 'not_started' ? 'Not Started' :
                                                        task.task_status === 'started' ? 'Started' :
                                                            task.task_status === 'completed' ? 'Completed' : task.status}
                                                </span>
                                            </div>

                                            {/* Task Details */}
                                            <div className="task-details">
                                                <div className="task-info-row">
                                                    <User size={16} />
                                                    <span>Requester: </span>
                                                    <Link to={task.requester_profile_link || `/users/${task.requester_username}`} className="requester-link">
                                                        @{task.requester_username}
                                                    </Link>
                                                </div>
                                                <div className="task-info-row">
                                                    <ExternalLink size={16} />
                                                    <span>Content to promote: </span>
                                                    <a href={task.content_url} target="_blank" rel="noopener noreferrer" className="content-link">
                                                        {task.content_url?.substring(0, 50)}...
                                                    </a>
                                                </div>
                                                <div className="task-info-row">
                                                    <DollarSign size={16} />
                                                    <span>Payment: ₹{task.budget}</span>
                                                </div>
                                            </div>

                                            <div className="task-actions">
                                                {/* Not Started - Show link input and Start Promotion button */}
                                                {(task.task_status === 'not_started' || task.status === 'assigned') && (
                                                    <div className="start-promotion-area">
                                                        <div className="input-with-icon" style={{ marginBottom: '10px' }}>
                                                            <ExternalLink size={18} />
                                                            <input
                                                                type="url"
                                                                placeholder="Enter your promotion link..."
                                                                value={promotionLinks[task.id] || ''}
                                                                onChange={e => setPromotionLinks({ ...promotionLinks, [task.id]: e.target.value })}
                                                            />
                                                        </div>
                                                        <button
                                                            className="btn btn-primary"
                                                            onClick={() => handleStartPromotion(task.id)}
                                                            disabled={!promotionLinks[task.id]}
                                                        >
                                                            <Play size={16} /> Start Promotion
                                                        </button>
                                                        <p className="help-text" style={{ fontSize: '12px', color: '#888', marginTop: '8px' }}>
                                                            Enter the link where you posted the promotion, then click Start.
                                                        </p>
                                                    </div>
                                                )}

                                                {/* Started - Show status and the link they posted */}
                                                {(task.task_status === 'started' || task.status === 'in_progress') && (
                                                    <div className="in-progress-area">
                                                        <div className="promotion-active">
                                                            <Clock size={16} />
                                                            <span>Promotion is active</span>
                                                        </div>
                                                        {task.promotion_url && (
                                                            <div className="posted-link">
                                                                <span>Your promotion: </span>
                                                                <a href={task.promotion_url} target="_blank" rel="noopener noreferrer">
                                                                    {task.promotion_url?.substring(0, 40)}...
                                                                </a>
                                                            </div>
                                                        )}
                                                        <p className="help-text" style={{ fontSize: '12px', color: '#888', marginTop: '8px' }}>
                                                            Keep your promotion live. Payment will be released after 15 hours.
                                                        </p>
                                                        <button
                                                            className="btn btn-danger"
                                                            onClick={() => handleCancelPromotion(task.id)}
                                                            style={{ marginTop: '12px', width: '100%' }}
                                                        >
                                                            <X size={16} /> Cancel Promotion
                                                        </button>
                                                    </div>
                                                )}

                                                {/* Completed - Show completion status */}
                                                {(task.task_status === 'completed' || task.status === 'completed') && (
                                                    <div className="completed-area">
                                                        <div className="completion-status">
                                                            <Check size={16} />
                                                            <span>Task completed! Payment released.</span>
                                                        </div>
                                                    </div>
                                                )}
                                            </div>
                                        </div>
                                    ))
                                )}
                            </div>
                        )}
                    </>
                )}
            </div>
        </div>
    );
}
