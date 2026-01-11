import { useState, useEffect } from 'react';
import { Wallet as WalletIcon, Plus, ArrowUpRight, ArrowDownLeft, Clock, TrendingUp, Loader2 } from 'lucide-react';
import api from '../../services/api';
import './Wallet.css';

export default function Wallet() {
    const [wallet, setWallet] = useState(null);
    const [transactions, setTransactions] = useState([]);
    const [isLoading, setIsLoading] = useState(true);
    const [addAmount, setAddAmount] = useState('');
    const [isAdding, setIsAdding] = useState(false);
    const [error, setError] = useState('');
    const [success, setSuccess] = useState('');

    useEffect(() => {
        fetchWallet();
        fetchTransactions();
    }, []);

    const fetchWallet = async () => {
        try {
            const response = await api.get('/payments/wallet');
            setWallet(response.data);
        } catch (error) {
            console.error('Error fetching wallet:', error);
        } finally {
            setIsLoading(false);
        }
    };

    const fetchTransactions = async () => {
        try {
            const response = await api.get('/payments/transactions');
            setTransactions(response.data.transactions || []);
        } catch (error) {
            console.error('Error fetching transactions:', error);
        }
    };

    const handleAddMoney = async () => {
        const amount = parseFloat(addAmount);
        if (!amount || amount <= 0) {
            setError('Please enter a valid amount');
            return;
        }

        setIsAdding(true);
        setError('');
        setSuccess('');

        try {
            const response = await api.post('/payments/add-money', { amount });
            setWallet(prev => ({ ...prev, balance: response.data.new_balance }));
            setAddAmount('');
            setSuccess(response.data.message);
            fetchTransactions(); // Refresh transaction list
        } catch (error) {
            setError(error.response?.data?.detail || 'Failed to add money');
        } finally {
            setIsAdding(false);
        }
    };

    const quickAmounts = [100, 500, 1000, 5000];

    const getTransactionIcon = (type) => {
        if (type === 'deposit' || type === 'escrow_release') {
            return <ArrowDownLeft className="tx-icon incoming" />;
        }
        return <ArrowUpRight className="tx-icon outgoing" />;
    };

    const getTransactionColor = (type) => {
        if (type === 'deposit' || type === 'escrow_release' || type === 'ad_credit') {
            return 'positive';
        }
        return 'negative';
    };

    const formatDate = (dateString) => {
        const date = new Date(dateString);
        return date.toLocaleDateString('en-IN', {
            day: 'numeric',
            month: 'short',
            hour: '2-digit',
            minute: '2-digit'
        });
    };

    if (isLoading) {
        return (
            <div className="wallet-page">
                <div className="loading-state">
                    <Loader2 className="spinner" size={32} />
                    <p>Loading wallet...</p>
                </div>
            </div>
        );
    }

    return (
        <div className="wallet-page">
            <h1 className="page-title">
                <WalletIcon size={28} />
                My Wallet
            </h1>

            {/* Balance Cards */}
            <div className="balance-cards">
                <div className="balance-card main-balance">
                    <div className="balance-label">Available Balance</div>
                    <div className="balance-amount">₹{(wallet?.balance || 0).toLocaleString('en-IN')}</div>
                </div>
                <div className="balance-card escrow-balance">
                    <div className="balance-label">
                        <Clock size={16} />
                        In Escrow
                    </div>
                    <div className="balance-amount">₹{(wallet?.escrow_balance || 0).toLocaleString('en-IN')}</div>
                    <div className="balance-hint">Held for active promotions</div>
                </div>
            </div>

            {/* Add Money Section */}
            <div className="add-money-section">
                <h2>Add Money</h2>

                {error && <div className="error-message">{error}</div>}
                {success && <div className="success-message">{success}</div>}

                <div className="quick-amounts">
                    {quickAmounts.map(amount => (
                        <button
                            key={amount}
                            className={`quick-amount-btn ${addAmount === String(amount) ? 'selected' : ''}`}
                            onClick={() => setAddAmount(String(amount))}
                        >
                            ₹{amount}
                        </button>
                    ))}
                </div>

                <div className="add-money-form">
                    <div className="amount-input-wrapper">
                        <span className="currency-symbol">₹</span>
                        <input
                            type="number"
                            placeholder="Enter amount"
                            value={addAmount}
                            onChange={(e) => setAddAmount(e.target.value)}
                            min="1"
                        />
                    </div>
                    <button
                        className="btn btn-primary add-btn"
                        onClick={handleAddMoney}
                        disabled={isAdding || !addAmount}
                    >
                        {isAdding ? (
                            <>
                                <Loader2 className="spinner" size={16} />
                                Adding...
                            </>
                        ) : (
                            <>
                                <Plus size={16} />
                                Add Money
                            </>
                        )}
                    </button>
                </div>
            </div>

            {/* Transaction History */}
            <div className="transactions-section">
                <h2>
                    <TrendingUp size={20} />
                    Transaction History
                </h2>

                {transactions.length === 0 ? (
                    <div className="empty-transactions">
                        <p>No transactions yet</p>
                        <p className="hint">Add money to get started</p>
                    </div>
                ) : (
                    <div className="transactions-list">
                        {transactions.map((tx) => (
                            <div key={tx.id} className="transaction-item">
                                <div className="tx-left">
                                    {getTransactionIcon(tx.type)}
                                    <div className="tx-details">
                                        <span className="tx-description">{tx.description}</span>
                                        <span className="tx-date">{formatDate(tx.created_at)}</span>
                                    </div>
                                </div>
                                <div className={`tx-amount ${getTransactionColor(tx.type)}`}>
                                    {tx.type === 'deposit' || tx.type === 'escrow_release' ? '+' : '-'}
                                    ₹{Math.abs(tx.amount).toLocaleString('en-IN')}
                                </div>
                            </div>
                        ))}
                    </div>
                )}
            </div>
        </div>
    );
}
