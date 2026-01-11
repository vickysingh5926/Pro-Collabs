import { useState, useEffect } from 'react';
import { TrendingUp, Users, DollarSign, Clock } from 'lucide-react';
import { useAuthStore } from '../../store/authStore';
import api from '../../services/api';
import './Dashboard.css';

// Categories and Platforms removed as requested


export default function Dashboard() {
    const user = useAuthStore((state) => state.user);

    const [stats, setStats] = useState({
        totalPromotions: 0,
        pendingPromotions: 0,
        walletBalance: 0,
        totalEarnings: 0,
    });

    // Fetch wallet balance on mount
    useEffect(() => {
        const fetchWalletBalance = async () => {
            try {
                const response = await api.get('/payments/wallet');
                setStats(prev => ({
                    ...prev,
                    walletBalance: response.data.balance || 0,
                }));
            } catch (error) {
                console.error('Error fetching wallet:', error);
            }
        };
        fetchWalletBalance();
    }, []);


    return (
        <div className="dashboard">
            {/* Welcome Section */}
            <div className="welcome-section">
                <div className="welcome-text">
                    <h1>Welcome back, {user?.username || 'Creator'}! 👋</h1>
                    <p>Discover trending content and grow your influence</p>
                </div>
            </div>

            {/* Stats Grid */}
            <div className="stats-grid">
                <div className="stat-card">
                    <div className="stat-icon" style={{ background: 'rgba(99, 102, 241, 0.2)' }}>
                        <TrendingUp size={24} color="#6366f1" />
                    </div>
                    <div className="stat-info">
                        <span className="stat-value">{stats.totalPromotions}</span>
                        <span className="stat-label">Total Promotions</span>
                    </div>
                </div>

                <div className="stat-card">
                    <div className="stat-icon" style={{ background: 'rgba(245, 158, 11, 0.2)' }}>
                        <Clock size={24} color="#f59e0b" />
                    </div>
                    <div className="stat-info">
                        <span className="stat-value">{stats.pendingPromotions}</span>
                        <span className="stat-label">Pending</span>
                    </div>
                </div>

                <div className="stat-card">
                    <div className="stat-icon" style={{ background: 'rgba(34, 197, 94, 0.2)' }}>
                        <DollarSign size={24} color="#22c55e" />
                    </div>
                    <div className="stat-info">
                        <span className="stat-value">₹{stats.walletBalance.toLocaleString()}</span>
                        <span className="stat-label">Wallet Balance</span>
                    </div>
                </div>

                <div className="stat-card">
                    <div className="stat-icon" style={{ background: 'rgba(236, 72, 153, 0.2)' }}>
                        <Users size={24} color="#ec4899" />
                    </div>
                    <div className="stat-info">
                        <span className="stat-value">₹{stats.totalEarnings.toLocaleString()}</span>
                        <span className="stat-label">Total Earnings</span>
                    </div>
                </div>
            </div>


        </div>
    );
}

// Trending Card Component with In-App YouTube Player
function TrendingCard({ platform, item }) {
    const [isPlaying, setIsPlaying] = useState(false);
    const playerRef = useRef(null);

    const getTwitterLink = (handle) => {
        return `https://twitter.com/${handle}`;
    };

    const handlePlayVideo = (e) => {
        e.preventDefault();
        setIsPlaying(true);
    };

    const handleFullscreen = () => {
        if (playerRef.current) {
            if (playerRef.current.requestFullscreen) {
                playerRef.current.requestFullscreen();
            } else if (playerRef.current.webkitRequestFullscreen) {
                playerRef.current.webkitRequestFullscreen();
            } else if (playerRef.current.msRequestFullscreen) {
                playerRef.current.msRequestFullscreen();
            }
        }
    };

    const handleCloseVideo = () => {
        // Exit fullscreen first if in fullscreen mode
        if (document.fullscreenElement || document.webkitFullscreenElement) {
            if (document.exitFullscreen) {
                document.exitFullscreen();
            } else if (document.webkitExitFullscreen) {
                document.webkitExitFullscreen();
            } else if (document.msExitFullscreen) {
                document.msExitFullscreen();
            }
        }
        // Then stop the video
        setIsPlaying(false);
    };

    return null;
}

