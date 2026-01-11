import { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { User, Instagram, Youtube, Twitter, Facebook, Edit2, Save, X, Link as LinkIcon, Loader2, MessageCircle, Camera } from 'lucide-react';
import { useAuthStore } from '../../store/authStore';
import api from '../../services/api';
import './Profile.css';

export default function Profile() {
    const { userId } = useParams();
    const navigate = useNavigate();
    const currentUser = useAuthStore((state) => state.user);
    const [isEditing, setIsEditing] = useState(false);
    const [isLoading, setIsLoading] = useState(true);
    const [isSaving, setIsSaving] = useState(false);
    const [isOwnProfile, setIsOwnProfile] = useState(true);
    const [profileUser, setProfileUser] = useState(null);

    const [profile, setProfile] = useState({
        username: '',
        display_name: '',
        bio: '',
        profile_image: '',
    });

    const [socialLinks, setSocialLinks] = useState({
        instagram: '',
        youtube: '',
        twitter: '',
        facebook: '',
    });

    const [editedProfile, setEditedProfile] = useState({ ...profile });
    const [editedSocialLinks, setEditedSocialLinks] = useState({ ...socialLinks });

    useEffect(() => {
        fetchProfile();
    }, [userId]);

    const fetchProfile = async () => {
        setIsLoading(true);
        try {
            // Determine if viewing own profile or another user's
            const viewingOther = userId && userId !== currentUser?.id;
            setIsOwnProfile(!viewingOther);

            // Get user profile
            const endpoint = viewingOther ? `/users/${userId}` : '/users/me';
            const profileRes = await api.get(endpoint);
            const userData = profileRes.data;

            setProfileUser(userData);

            setProfile({
                username: userData.username || '',
                display_name: userData.display_name || '',
                bio: userData.bio || '',
                profile_image: userData.profile_image || '',
            });

            // Get social accounts
            try {
                const socialEndpoint = viewingOther ? `/users/${userId}/social-accounts` : '/users/me/social-accounts';
                const socialRes = await api.get(socialEndpoint);
                const accounts = socialRes.data || [];

                const links = { instagram: '', youtube: '', twitter: '', facebook: '' };
                accounts.forEach((acc) => {
                    if (acc.platform && links.hasOwnProperty(acc.platform.toLowerCase())) {
                        links[acc.platform.toLowerCase()] = acc.profile_url || '';
                    }
                });
                setSocialLinks(links);
            } catch (e) {
                console.log('No social accounts yet');
            }
        } catch (error) {
            console.error('Error fetching profile:', error);
        } finally {
            setIsLoading(false);
        }
    };

    const handleStartChat = () => {
        // Navigate to chat page - the chat component will handle starting the conversation
        navigate('/chat', { state: { startChatWith: profileUser } });
    };

    const handleEdit = () => {
        setEditedProfile({ ...profile });
        setEditedSocialLinks({ ...socialLinks });
        setIsEditing(true);
    };

    const handleCancel = () => {
        setIsEditing(false);
    };

    const fileInputRef = useRef(null);

    const handlePhotoUpload = (event) => {
        const file = event.target.files[0];
        if (!file) return;

        // Validate file type
        if (!file.type.startsWith('image/')) {
            alert('Please select an image file');
            return;
        }

        // Validate file size (max 5MB)
        if (file.size > 5 * 1024 * 1024) {
            alert('Image size should be less than 5MB');
            return;
        }

        // Convert to base64 data URL
        const reader = new FileReader();
        reader.onload = (e) => {
            setEditedProfile(prev => ({
                ...prev,
                profile_image: e.target.result
            }));
        };
        reader.readAsDataURL(file);
    };

    const handleSave = async () => {
        setIsSaving(true);
        try {
            // Update profile using PUT
            await api.put('/users/me', {
                bio: editedProfile.bio,
                profile_image: editedProfile.profile_image,
            });

            // Update social accounts
            for (const [platform, url] of Object.entries(editedSocialLinks)) {
                if (url && url.trim()) {
                    try {
                        await api.post('/users/me/social-accounts', {
                            platform: platform,
                            handle: extractUsername(url, platform),
                            profile_url: url,
                        });
                    } catch (e) {
                        // If already exists, that's okay
                        console.log(`Social account ${platform} may already exist`);
                    }
                }
            }

            setProfile({ ...editedProfile });
            setSocialLinks({ ...editedSocialLinks });
            setIsEditing(false);
            alert('Profile updated successfully!');
        } catch (error) {
            console.error('Error saving profile:', error);
            alert('Failed to save profile: ' + (error.response?.data?.detail || error.message));
        } finally {
            setIsSaving(false);
        }
    };

    const extractUsername = (url, platform) => {
        // Extract username from URL
        try {
            const urlObj = new URL(url);
            const path = urlObj.pathname.replace(/^\/|\/$/g, '');
            return path.split('/')[0] || url;
        } catch {
            return url;
        }
    };

    const getSocialIcon = (platform) => {
        const icons = {
            instagram: <Instagram size={20} />,
            youtube: <Youtube size={20} />,
            twitter: <Twitter size={20} />,
            facebook: <Facebook size={20} />,
        };
        return icons[platform] || <LinkIcon size={20} />;
    };

    const getSocialColor = (platform) => {
        const colors = {
            instagram: '#E4405F',
            youtube: '#FF0000',
            twitter: '#1DA1F2',
            facebook: '#1877F2',
        };
        return colors[platform] || '#6366f1';
    };

    if (isLoading) {
        return (
            <div className="profile-page">
                <div className="loading-state">
                    <Loader2 className="spinner" size={32} />
                    <p>Loading profile...</p>
                </div>
            </div>
        );
    }

    return (
        <div className="profile-page">
            <div className="profile-container">
                {/* Profile Header */}
                <div className="profile-header">
                    <div className="profile-avatar">
                        {profile.profile_image ? (
                            <img src={profile.profile_image} alt={profile.username} />
                        ) : (
                            <User size={48} />
                        )}
                    </div>
                    <div className="profile-info">
                        <h1>{profile.display_name || profile.username || 'User'}</h1>
                        <p className="username">@{profile.username}</p>
                    </div>
                    <div className="profile-actions">
                        {/* Start Chat button - only on other users' profiles */}
                        {!isOwnProfile && profileUser && (
                            <button className="btn btn-secondary chat-btn" onClick={handleStartChat}>
                                <MessageCircle size={16} /> Message
                            </button>
                        )}
                        {/* Edit button - only on own profile */}
                        {isOwnProfile && !isEditing && (
                            <button className="btn btn-primary edit-btn" onClick={handleEdit}>
                                <Edit2 size={16} /> Edit Profile
                            </button>
                        )}
                    </div>
                </div>

                {/* Profile Content */}
                <div className="profile-content">
                    {isEditing ? (
                        /* Edit Mode */
                        <div className="edit-form">
                            {/* Profile Photo Upload */}
                            <div className="form-section">
                                <h3>Profile Photo</h3>
                                <div className="photo-upload-section">
                                    <div className="photo-preview">
                                        {editedProfile.profile_image ? (
                                            <img src={editedProfile.profile_image} alt="Profile" />
                                        ) : (
                                            <User size={48} />
                                        )}
                                        <button
                                            type="button"
                                            className="photo-change-btn"
                                            onClick={() => fileInputRef.current?.click()}
                                        >
                                            <Camera size={16} />
                                        </button>
                                    </div>
                                    <input
                                        ref={fileInputRef}
                                        type="file"
                                        accept="image/*"
                                        onChange={handlePhotoUpload}
                                        style={{ display: 'none' }}
                                    />
                                    <p className="photo-hint">Click the camera icon to upload a new photo (max 5MB)</p>
                                </div>
                            </div>

                            <div className="form-section">
                                <h3>Basic Info</h3>
                                <div className="form-group">
                                    <label>Display Name</label>
                                    <input
                                        type="text"
                                        value={editedProfile.display_name}
                                        onChange={(e) => setEditedProfile({ ...editedProfile, display_name: e.target.value })}
                                        placeholder="Your display name"
                                    />
                                </div>
                                <div className="form-group">
                                    <label>Bio</label>
                                    <textarea
                                        value={editedProfile.bio}
                                        onChange={(e) => setEditedProfile({ ...editedProfile, bio: e.target.value })}
                                        placeholder="Write a short bio about yourself..."
                                        rows={4}
                                    />
                                </div>
                            </div>

                            <div className="form-section">
                                <h3>Social Media Links</h3>
                                <p className="form-hint">Add your social media profile URLs (optional)</p>

                                {Object.entries(editedSocialLinks).map(([platform, url]) => (
                                    <div className="form-group social-input" key={platform}>
                                        <label>
                                            <span className="social-icon" style={{ color: getSocialColor(platform) }}>
                                                {getSocialIcon(platform)}
                                            </span>
                                            {platform.charAt(0).toUpperCase() + platform.slice(1)}
                                        </label>
                                        <input
                                            type="url"
                                            value={url}
                                            onChange={(e) => setEditedSocialLinks({ ...editedSocialLinks, [platform]: e.target.value })}
                                            placeholder={`https://${platform}.com/yourprofile`}
                                        />
                                    </div>
                                ))}
                            </div>

                            <div className="form-actions">
                                <button className="btn btn-secondary" onClick={handleCancel}>
                                    <X size={16} /> Cancel
                                </button>
                                <button className="btn btn-primary" onClick={handleSave} disabled={isSaving}>
                                    {isSaving ? <Loader2 className="spinner" size={16} /> : <Save size={16} />}
                                    Save Changes
                                </button>
                            </div>
                        </div>
                    ) : (
                        /* View Mode */
                        <>
                            <div className="profile-section">
                                <h3>Bio</h3>
                                <p className="bio-text">{profile.bio || 'No bio yet. Click Edit Profile to add one!'}</p>
                            </div>

                            <div className="profile-section">
                                <h3>Social Media</h3>
                                <div className="social-links">
                                    {Object.entries(socialLinks).map(([platform, url]) => (
                                        <div key={platform} className={`social-link-item ${url ? 'active' : 'inactive'}`}>
                                            <span className="social-icon" style={{ color: url ? getSocialColor(platform) : '#666' }}>
                                                {getSocialIcon(platform)}
                                            </span>
                                            <span className="platform-name">{platform.charAt(0).toUpperCase() + platform.slice(1)}</span>
                                            {url ? (
                                                <a href={url} target="_blank" rel="noopener noreferrer" className="social-url">
                                                    <LinkIcon size={14} /> View Profile
                                                </a>
                                            ) : (
                                                <span className="not-linked">Not linked</span>
                                            )}
                                        </div>
                                    ))}
                                </div>
                            </div>
                        </>
                    )}
                </div>
            </div>
        </div >
    );
}
