import React, { useState, useEffect } from 'react';
import Sidebar from '../components/layout/Sidebar';
import { User, Bell, Lock, Save, Mail, CheckCircle2, AlertCircle } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { API_URL } from '../lib/config';

/**
 * Settings page for HR and Candidate users.
 * Allows configuration of profile details, notifications, password updates, 
 * account deactivation, and SMTP credentials (HR only).
 */
export default function Settings() {
    const { user, authFetch, setUser, logout } = useAuth();
    const [activeTab, setActiveTab] = useState('profile');
    const [loading, setLoading] = useState(false);

    // Profile state
    const [profileName, setProfileName] = useState('');

    // Notifications state
    const [emailAlerts, setEmailAlerts] = useState(true);

    // Security - Password change state
    const [showChangePasswordForm, setShowChangePasswordForm] = useState(false);
    const [currentPassword, setCurrentPassword] = useState('');
    const [newPassword, setNewPassword] = useState('');
    const [confirmNewPassword, setConfirmNewPassword] = useState('');

    // Security - Account deactivation state
    const [showDeactivateForm, setShowDeactivateForm] = useState(false);
    const [deactivatePassword, setDeactivatePassword] = useState('');
    const [deactivateConfirmText, setDeactivateConfirmText] = useState('');

    // SMTP form state
    const [smtpEmail, setSmtpEmail] = useState('');
    const [smtpHost, setSmtpHost] = useState('');
    const [smtpPort, setSmtpPort] = useState(587);
    const [smtpPassword, setSmtpPassword] = useState('');
    const [hasSavedPassword, setHasSavedPassword] = useState(false);

    // Inline feedback state
    const [smtpFetchError, setSmtpFetchError] = useState('');
    const [saveStatus, setSaveStatus] = useState(null); // null | 'success' | 'error'
    const [saveMessage, setSaveMessage] = useState('');

    // SMTP validation errors
    const [smtpErrors, setSmtpErrors] = useState({});

    // Synchronise states when user context is loaded
    useEffect(() => {
        if (user) {
            setProfileName(user.name || '');
            setEmailAlerts(user.email_alerts !== false);
        }
    }, [user]);

    // Fetch SMTP settings when the HR user loads the smtp tab
    useEffect(() => {
        if (user?.role === 'hr') {
            const fetchSmtp = async () => {
                setSmtpFetchError('');
                try {
                    const res = await authFetch('/api/hr/smtp-settings');
                    if (res.ok) {
                        const data = await res.json();
                        setSmtpEmail(data.smtp_email || '');
                        setSmtpHost(data.smtp_host || '');
                        setSmtpPort(data.smtp_port || 587);
                        if (data.smtp_password) {
                            setSmtpPassword(data.smtp_password);
                            setHasSavedPassword(true);
                        }
                    } else {
                        setSmtpFetchError('Failed to retrieve your SMTP credentials.');
                    }
                } catch (err) {
                    console.error(err);
                    setSmtpFetchError('Network error loading SMTP settings.');
                }
            };
            fetchSmtp();
        }
    }, [user]);

    /**
     * Validate the SMTP form fields before submitting.
     * @returns {boolean} True if all fields are valid, false otherwise.
     */
    const validateSmtp = () => {
        const errors = {};
        const emailRe = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

        if (!smtpEmail.trim()) errors.smtpEmail = 'SMTP email is required.';
        else if (!emailRe.test(smtpEmail.trim())) errors.smtpEmail = 'Must be a valid email address.';

        if (!smtpHost.trim()) errors.smtpHost = 'SMTP host is required.';
        else if (smtpHost.trim().length > 253) errors.smtpHost = 'Host is too long (max 253 chars).';

        const portNum = parseInt(smtpPort, 10);
        if (isNaN(portNum) || portNum < 1 || portNum > 65535) {
            errors.smtpPort = 'Port must be between 1 and 65535.';
        }

        if (!smtpPassword && !hasSavedPassword) {
            errors.smtpPassword = 'SMTP password is required.';
        } else if (smtpPassword && smtpPassword !== '********' && smtpPassword.length > 500) {
            errors.smtpPassword = 'Password is too long (max 500 chars).';
        }

        setSmtpErrors(errors);
        return Object.keys(errors).length === 0;
    };

    /**
     * Save settings for the currently active tab.
     */
    const handleSave = async () => {
        setSaveStatus(null);
        setSaveMessage('');

        if (activeTab === 'profile') {
            if (!profileName.trim()) {
                setSaveStatus('error');
                setSaveMessage('Profile name cannot be empty.');
                return;
            }
            setLoading(true);
            try {
                const res = await authFetch('/api/settings/profile', {
                    method: 'PUT',
                    body: JSON.stringify({ name: profileName.trim() })
                });
                const data = await res.json();
                if (res.ok) {
                    setSaveStatus('success');
                    setSaveMessage('Profile settings saved successfully!');
                    setUser({ ...user, name: profileName.trim() });
                } else {
                    setSaveStatus('error');
                    setSaveMessage(data.error?.message || data.detail || 'Failed to save profile settings.');
                }
            } catch (err) {
                console.error(err);
                setSaveStatus('error');
                setSaveMessage('Network error. Failed to save profile settings.');
            } finally {
                setLoading(false);
            }
        } else if (activeTab === 'notifications') {
            setLoading(true);
            try {
                const res = await authFetch('/api/settings/notifications', {
                    method: 'PUT',
                    body: JSON.stringify({ email_alerts: emailAlerts })
                });
                const data = await res.json();
                if (res.ok) {
                    setSaveStatus('success');
                    setSaveMessage('Notification preferences saved successfully!');
                    setUser({ ...user, email_alerts: emailAlerts });
                } else {
                    setSaveStatus('error');
                    setSaveMessage(data.error?.message || data.detail || 'Failed to save notification settings.');
                }
            } catch (err) {
                console.error(err);
                setSaveStatus('error');
                setSaveMessage('Network error. Failed to save notification settings.');
            } finally {
                setLoading(false);
            }
        } else if (activeTab === 'security') {
            if (showChangePasswordForm) {
                if (!currentPassword) {
                    setSaveStatus('error');
                    setSaveMessage('Please enter your current password.');
                    return;
                }
                if (newPassword.length < 8) {
                    setSaveStatus('error');
                    setSaveMessage('New password must be at least 8 characters.');
                    return;
                }
                if (newPassword !== confirmNewPassword) {
                    setSaveStatus('error');
                    setSaveMessage('New passwords do not match.');
                    return;
                }
                setLoading(true);
                try {
                    const res = await authFetch('/api/settings/change-password', {
                        method: 'PUT',
                        body: JSON.stringify({
                            current_password: currentPassword,
                            new_password: newPassword
                        })
                    });
                    const data = await res.json();
                    if (res.ok) {
                        setSaveStatus('success');
                        setSaveMessage('Password changed successfully!');
                        setCurrentPassword('');
                        setNewPassword('');
                        setConfirmNewPassword('');
                        setShowChangePasswordForm(false);
                    } else {
                        setSaveStatus('error');
                        setSaveMessage(data.error?.message || data.detail || 'Failed to update password.');
                    }
                } catch (err) {
                    console.error(err);
                    setSaveStatus('error');
                    setSaveMessage('Network error updating password.');
                } finally {
                    setLoading(false);
                }
            } else if (showDeactivateForm) {
                if (deactivateConfirmText !== 'DELETE') {
                    setSaveStatus('error');
                    setSaveMessage('Please type DELETE to confirm deactivation.');
                    return;
                }
                if (!deactivatePassword) {
                    setSaveStatus('error');
                    setSaveMessage('Please enter your password to confirm deactivation.');
                    return;
                }
                setLoading(true);
                try {
                    const res = await authFetch('/api/settings/deactivate', {
                        method: 'DELETE',
                        body: JSON.stringify({ password: deactivatePassword })
                    });
                    const data = await res.json();
                    if (res.ok) {
                        setSaveStatus('success');
                        setSaveMessage('Account deactivated. Logging you out...');
                        setTimeout(() => {
                            logout();
                            window.location.href = '/login';
                        }, 1500);
                    } else {
                        setSaveStatus('error');
                        setSaveMessage(data.error?.message || data.detail || 'Failed to deactivate account.');
                    }
                } catch (err) {
                    console.error(err);
                    setSaveStatus('error');
                    setSaveMessage('Network error deactivating account.');
                } finally {
                    setLoading(false);
                }
            } else {
                setSaveStatus('error');
                setSaveMessage('Please select a security action first.');
            }
        } else if (activeTab === 'smtp') {
            if (!validateSmtp()) return;

            setLoading(true);
            try {
                const res = await authFetch('/api/hr/smtp-settings', {
                    method: 'PUT',
                    body: JSON.stringify({
                        smtp_email: smtpEmail.trim(),
                        smtp_host: smtpHost.trim(),
                        smtp_port: parseInt(smtpPort, 10),
                        // Only send password if user entered a new one (not the redacted placeholder)
                        smtp_password: smtpPassword === '********' ? '' : smtpPassword
                    })
                });
                if (res.ok) {
                    setSaveStatus('success');
                    setSaveMessage('SMTP settings saved successfully! You can now send candidate decision emails.');
                    setHasSavedPassword(true);
                    setSmtpPassword('********');
                } else {
                    const data = await res.json();
                    setSaveStatus('error');
                    setSaveMessage(data.error?.message || data.detail || 'Failed to save SMTP settings.');
                }
            } catch (err) {
                console.error(err);
                setSaveStatus('error');
                setSaveMessage('Network error. Please check your connection and try again.');
            } finally {
                setLoading(false);
            }
        }

        // Auto-clear feedback after 5 seconds
        setTimeout(() => { setSaveStatus(null); setSaveMessage(''); }, 5000);
    };

    return (
        <div className="flex min-h-screen bg-slate-50 font-sans">
            <Sidebar />
            <main className="flex-1 ml-64 p-8">
                <header className="mb-8">
                    <h1 className="text-2xl font-bold text-gray-900">Settings</h1>
                    <p className="text-sm text-gray-500">Manage your account and preferences</p>
                </header>

                <div className="grid grid-cols-12 gap-8">
                    {/* Settings Navigation */}
                    <div className="col-span-3">
                        <div className="bg-white rounded-xl shadow-sm border border-gray-100 overflow-hidden">
                            <nav className="flex flex-col p-2 space-y-1">
                                <button
                                    onClick={() => { setActiveTab('profile'); setSaveStatus(null); }}
                                    className={`flex items-center px-4 py-3 text-sm font-medium rounded-lg transition-colors ${activeTab === 'profile' ? 'bg-blue-50 text-blue-600' : 'text-gray-600 hover:bg-gray-50'}`}
                                >
                                    <User size={18} className="mr-3" /> Profile Info
                                </button>
                                <button
                                    onClick={() => { setActiveTab('notifications'); setSaveStatus(null); }}
                                    className={`flex items-center px-4 py-3 text-sm font-medium rounded-lg transition-colors ${activeTab === 'notifications' ? 'bg-blue-50 text-blue-600' : 'text-gray-600 hover:bg-gray-50'}`}
                                >
                                    <Bell size={18} className="mr-3" /> Notifications
                                </button>
                                <button
                                    onClick={() => { setActiveTab('security'); setSaveStatus(null); }}
                                    className={`flex items-center px-4 py-3 text-sm font-medium rounded-lg transition-colors ${activeTab === 'security' ? 'bg-blue-50 text-blue-600' : 'text-gray-600 hover:bg-gray-50'}`}
                                >
                                    <Lock size={18} className="mr-3" /> Security
                                </button>
                                {user?.role === 'hr' && (
                                    <button
                                        onClick={() => { setActiveTab('smtp'); setSaveStatus(null); }}
                                        className={`flex items-center px-4 py-3 text-sm font-medium rounded-lg transition-colors ${activeTab === 'smtp' ? 'bg-blue-50 text-blue-600' : 'text-gray-600 hover:bg-gray-50'}`}
                                    >
                                        <Mail size={18} className="mr-3" /> Email SMTP
                                    </button>
                                )}
                            </nav>
                        </div>
                    </div>

                    {/* Main Content Area */}
                    <div className="col-span-9 space-y-6">
                        {activeTab === 'profile' && (
                            <div className="bg-white p-6 rounded-xl shadow-sm border border-gray-100">
                                <h2 className="text-lg font-bold text-gray-900 mb-6">Profile Information</h2>
                                <div className="grid grid-cols-2 gap-6">
                                    <div className="space-y-2">
                                        <label className="text-sm font-medium text-gray-700">Full Name</label>
                                        <input
                                            type="text"
                                            value={profileName}
                                            onChange={(e) => setProfileName(e.target.value)}
                                            className="w-full p-2 border border-gray-200 rounded-lg focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 outline-none"
                                        />
                                    </div>
                                    <div className="space-y-2">
                                        <label className="text-sm font-medium text-gray-700">Email Address</label>
                                        <input
                                            type="email"
                                            defaultValue={user?.email || ''}
                                            readOnly
                                            className="w-full p-2 border border-gray-200 rounded-lg bg-gray-50 text-gray-500 outline-none cursor-not-allowed"
                                        />
                                    </div>
                                </div>
                            </div>
                        )}

                        {activeTab === 'notifications' && (
                            <div className="bg-white p-6 rounded-xl shadow-sm border border-gray-100">
                                <h2 className="text-lg font-bold text-gray-900 mb-6">Notification Preferences</h2>
                                <div className="space-y-6">
                                    <div className="flex items-center justify-between">
                                        <div>
                                            <h4 className="font-medium text-gray-900">Email Alerts</h4>
                                            <p className="text-sm text-gray-500">Receive emails when a candidate is successfully analyzed.</p>
                                        </div>
                                        <label className="relative inline-flex items-center cursor-pointer">
                                            <input
                                                type="checkbox"
                                                className="sr-only peer"
                                                checked={emailAlerts}
                                                onChange={(e) => setEmailAlerts(e.target.checked)}
                                            />
                                            <div className="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-4 peer-focus:ring-blue-300 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-blue-600"></div>
                                        </label>
                                    </div>
                                </div>
                            </div>
                        )}

                        {activeTab === 'security' && (
                            <div className="bg-white p-6 rounded-xl shadow-sm border border-gray-100">
                                <h2 className="text-lg font-bold text-gray-900 mb-6">Security Settings</h2>
                                <div className="space-y-6">
                                    {/* Change Password form toggle */}
                                    <div className="border-b border-gray-100 pb-6">
                                        <button
                                            onClick={() => {
                                                setShowChangePasswordForm(!showChangePasswordForm);
                                                setShowDeactivateForm(false);
                                                setSaveStatus(null);
                                                setSaveMessage('');
                                            }}
                                            className="text-blue-600 font-medium hover:underline text-sm block"
                                        >
                                            {showChangePasswordForm ? 'Hide Password Options' : 'Change Password'}
                                        </button>

                                        {showChangePasswordForm && (
                                            <div className="mt-4 space-y-4 max-w-md bg-slate-50 p-4 rounded-xl border border-slate-100">
                                                <div className="space-y-1">
                                                    <label className="text-xs font-semibold text-gray-600">Current Password</label>
                                                    <input
                                                        type="password"
                                                        value={currentPassword}
                                                        onChange={(e) => setCurrentPassword(e.target.value)}
                                                        className="w-full p-2 border border-gray-200 bg-white rounded-lg outline-none text-sm focus:ring-2 focus:ring-blue-500/20"
                                                    />
                                                </div>
                                                <div className="space-y-1">
                                                    <label className="text-xs font-semibold text-gray-600">New Password (min 8 characters)</label>
                                                    <input
                                                        type="password"
                                                        value={newPassword}
                                                        onChange={(e) => setNewPassword(e.target.value)}
                                                        className="w-full p-2 border border-gray-200 bg-white rounded-lg outline-none text-sm focus:ring-2 focus:ring-blue-500/20"
                                                    />
                                                </div>
                                                <div className="space-y-1">
                                                    <label className="text-xs font-semibold text-gray-600">Confirm New Password</label>
                                                    <input
                                                        type="password"
                                                        value={confirmNewPassword}
                                                        onChange={(e) => setConfirmNewPassword(e.target.value)}
                                                        className="w-full p-2 border border-gray-200 bg-white rounded-lg outline-none text-sm focus:ring-2 focus:ring-blue-500/20"
                                                    />
                                                </div>
                                            </div>
                                        )}
                                    </div>

                                    {/* Deactivate account form toggle */}
                                    <div>
                                        <button
                                            onClick={() => {
                                                setShowDeactivateForm(!showDeactivateForm);
                                                setShowChangePasswordForm(false);
                                                setSaveStatus(null);
                                                setSaveMessage('');
                                            }}
                                            className="text-red-600 font-medium hover:underline text-sm block"
                                        >
                                            {showDeactivateForm ? 'Cancel Deactivation' : 'Deactivate Account'}
                                        </button>

                                        {showDeactivateForm && (
                                            <div className="mt-4 space-y-4 max-w-md bg-red-50/50 p-4 rounded-xl border border-red-100">
                                                <p className="text-xs text-red-700 font-medium leading-relaxed">
                                                    ⚠️ Warning: Deactivating your account is permanent. It will instantly delete your user login, all your job postings, and all candidate evaluation metrics. This cannot be undone.
                                                </p>
                                                <div className="space-y-1">
                                                    <label className="text-xs font-semibold text-red-900">Type "DELETE" to confirm:</label>
                                                    <input
                                                        type="text"
                                                        placeholder="DELETE"
                                                        value={deactivateConfirmText}
                                                        onChange={(e) => setDeactivateConfirmText(e.target.value)}
                                                        className="w-full p-2 border border-red-200 bg-white rounded-lg outline-none text-sm focus:ring-2 focus:ring-red-500/20"
                                                    />
                                                </div>
                                                <div className="space-y-1">
                                                    <label className="text-xs font-semibold text-red-900">Verify Account Password:</label>
                                                    <input
                                                        type="password"
                                                        value={deactivatePassword}
                                                        onChange={(e) => setDeactivatePassword(e.target.value)}
                                                        className="w-full p-2 border border-red-200 bg-white rounded-lg outline-none text-sm focus:ring-2 focus:ring-red-500/20"
                                                    />
                                                </div>
                                            </div>
                                        )}
                                    </div>
                                </div>
                            </div>
                        )}

                        {activeTab === 'smtp' && user?.role === 'hr' && (
                            <div className="bg-white p-6 rounded-xl shadow-sm border border-gray-100">
                                <h2 className="text-lg font-bold text-gray-900 mb-2">Custom SMTP Settings</h2>
                                <p className="text-xs text-gray-500 mb-6">
                                    Configure your SMTP server to send candidate decision emails from your own domain.
                                    Used when you Approve or Reject candidates in the HR Dashboard.
                                </p>

                                {/* SMTP fetch error */}
                                {smtpFetchError && (
                                    <div className="flex items-center gap-2 bg-red-50 border border-red-200 text-red-700 text-sm p-3 rounded-lg mb-4">
                                        <AlertCircle size={16} /> {smtpFetchError}
                                    </div>
                                )}

                                <div className="grid grid-cols-2 gap-6">
                                    <div className="space-y-1">
                                        <label className="text-sm font-medium text-gray-700">SMTP Host</label>
                                        <input
                                            type="text"
                                            value={smtpHost}
                                            onChange={(e) => setSmtpHost(e.target.value)}
                                            placeholder="e.g. smtp.gmail.com"
                                            className={`w-full p-2 border rounded-lg focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 outline-none ${smtpErrors.smtpHost ? 'border-red-400' : 'border-gray-200'}`}
                                        />
                                        {smtpErrors.smtpHost && <p className="text-xs text-red-500">{smtpErrors.smtpHost}</p>}
                                    </div>
                                    <div className="space-y-1">
                                        <label className="text-sm font-medium text-gray-700">SMTP Port</label>
                                        <input
                                            type="number"
                                            value={smtpPort}
                                            onChange={(e) => setSmtpPort(e.target.value)}
                                            placeholder="e.g. 587"
                                            min={1}
                                            max={65535}
                                            className={`w-full p-2 border rounded-lg focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 outline-none ${smtpErrors.smtpPort ? 'border-red-400' : 'border-gray-200'}`}
                                        />
                                        {smtpErrors.smtpPort && <p className="text-xs text-red-500">{smtpErrors.smtpPort}</p>}
                                    </div>
                                    <div className="space-y-1">
                                        <label className="text-sm font-medium text-gray-700">SMTP Email (From Address)</label>
                                        <input
                                            type="email"
                                            value={smtpEmail}
                                            onChange={(e) => setSmtpEmail(e.target.value)}
                                            placeholder="your-email@example.com"
                                            className={`w-full p-2 border rounded-lg focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 outline-none ${smtpErrors.smtpEmail ? 'border-red-400' : 'border-gray-200'}`}
                                        />
                                        {smtpErrors.smtpEmail && <p className="text-xs text-red-500">{smtpErrors.smtpEmail}</p>}
                                    </div>
                                    <div className="space-y-1">
                                        <label className="text-sm font-medium text-gray-700 flex items-center">
                                            SMTP Password / App Password
                                            {smtpPassword === '********' ? (
                                                hasSavedPassword && (
                                                    <span className="ml-2 text-xs bg-green-100 text-green-700 px-2 py-0.5 rounded-full font-medium border border-green-200">
                                                        saved
                                                    </span>
                                                )
                                            ) : (
                                                <span className="ml-2 text-xs bg-amber-100 text-amber-700 px-2 py-0.5 rounded-full font-medium border border-amber-200">
                                                    editing...
                                                </span>
                                            )}
                                        </label>
                                        <input
                                            type="password"
                                            value={smtpPassword}
                                            onChange={(e) => setSmtpPassword(e.target.value)}
                                            onFocus={() => { if (smtpPassword === '********') setSmtpPassword(''); }}
                                            onBlur={() => { if (smtpPassword === '' && hasSavedPassword) setSmtpPassword('********'); }}
                                            placeholder={smtpPassword === '********' ? 'Click here and type new password to change' : 'Enter your Gmail App Password'}
                                            className={`w-full p-2 border rounded-lg focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 outline-none ${smtpErrors.smtpPassword ? 'border-red-400' : smtpPassword === '********' ? 'border-green-300 bg-green-50' : 'border-gray-200'}`}
                                        />
                                        {smtpErrors.smtpPassword && <p className="text-xs text-red-500">{smtpErrors.smtpPassword}</p>}
                                        <p className="text-xs text-gray-400">For Gmail, use an App Password (not your account password). Spaces in the password are OK.</p>
                                    </div>
                                </div>
                            </div>
                        )}

                        {/* Inline Save Feedback Banner */}
                        {saveStatus && (
                            <div className={`flex items-center gap-2 text-sm p-3 rounded-lg ${saveStatus === 'success' ? 'bg-green-50 border border-green-200 text-green-700' : 'bg-red-50 border border-red-200 text-red-700'}`}>
                                {saveStatus === 'success' ? <CheckCircle2 size={16} /> : <AlertCircle size={16} />}
                                {saveMessage}
                            </div>
                        )}

                        {/* Save Actions */}
                        <div className="flex justify-end pt-2">
                            <button
                                onClick={handleSave}
                                disabled={loading}
                                className="bg-blue-600 text-white px-6 py-2 rounded-lg font-medium hover:bg-blue-700 transition-colors flex items-center shadow-lg hover:shadow-xl disabled:opacity-60 disabled:cursor-not-allowed"
                            >
                                {loading ? 'Saving...' : <><Save size={18} className="mr-2" /> Save Changes</>}
                            </button>
                        </div>
                    </div>
                </div>
            </main>
        </div>
    );
}
