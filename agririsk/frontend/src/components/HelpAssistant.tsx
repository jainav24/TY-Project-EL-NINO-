import React, { useState, useEffect, useRef } from 'react';
import { useLocation } from 'react-router-dom';
import { postAssistant, type AssistantResponse } from '../lib/api';

interface Message {
  id: string;
  sender: 'user' | 'assistant';
  text: string;
  mode?: 'ai' | 'fallback';
  sourceEntries?: string[];
  disclaimer?: string;
}

const STARTER_PROMPTS: Record<string, { en: string[]; hi: string[]; mr: string[] }> = {
  apply: {
    en: [
      'What personal details and consent are required on Step 1?',
      'How is the gross premium calculated on Step 3?',
      'What does the 80% parameter band mean?',
      'Why is coverage guaranteed even in high risk?',
      'How does the farmer premium cap work?',
      'How are scheme contributions split and adjusted?',
    ],
    hi: [
      'चरण 1 पर कौन से व्यक्तिगत विवरण और सहमति आवश्यक हैं?',
      'चरण 3 पर बीमा प्रीमियम की गणना कैसे की जाती है?',
      '80% पैरामीटर अनिश्चितता बैंड का क्या अर्थ है?',
      'उच्च जोखिम में भी बीमा क्यों मिलता है?',
      'किसान प्रीमियम कैप कैसे काम करता है?',
      'योजनाओं का योगदान कैसे विभाजित और समायोजित होता है?',
    ],
    mr: [
      'पायरी 1 वर कोणते वैयक्तिक तपशील आणि संमती आवश्यक आहे?',
      'पायरी 3 वर विमा हप्त्याची (प्रीमियम) गणना कशी केली जाते?',
      '80% पॅरामीटर अनिश्चितता बँडचा अर्थ काय आहे?',
      'जास्त धोक्यातही विमा संरक्षण का दिले जाते?',
      'शेतकरी प्रीमियम मर्यादा (कॅप) कशी कार्य करते?',
      'योजनांचे योगदान कसे विभागले आणि समायोजित केले जाते?',
    ],
  },
  policies: {
    en: [
      'What does simulated outcome mean in the register?',
      'How are government and sponsor shares split?',
      'Why does status show Bound?',
    ],
    hi: [
      'पॉलिसी रजिस्टर में सिम्युलेटेड परिणाम का क्या अर्थ है?',
      'सरकारी और प्रायोजक सब्सिडी कैसे विभाजित होती है?',
      'पॉलिसी का स्टेटस बाउंड क्यों है?',
    ],
    mr: [
      'नोंदवहीत सिम्युलेटेड निकालाचा अर्थ काय आहे?',
      'सरकारी आणि प्रायोजक हिस्सा कसा विभागला जातो?',
      'पॉलिसी स्थिती बाउंड का दिसते?',
    ],
  },
  analysis: {
    en: [
      'What does the ONI index measure?',
      'How does El Niño impact claim probability?',
      'What is the difference between claim trigger and settlement?',
    ],
    hi: [
      'ओएनआई (ONI) सूचकांक क्या मापता है?',
      'एल नीनो दावा संभावना को कैसे प्रभावित करता है?',
      'दावा ट्रिगर और भुगतान में क्या अंतर है?',
    ],
    mr: [
      'ONI निर्देशांक काय मोजतो?',
      'एल निनोचा दावा संभाव्यतेवर काय परिणाम होतो?',
      'दावा ट्रिगर आणि नुकसानभरपाई यात काय फरक आहे?',
    ],
  },
  advisory: {
    en: [
      'What agronomic advisories are provided?',
      'Why is an advisory attached to high risk tiers?',
    ],
    hi: [
      'कौन सी कृषि सलाहें प्रदान की जाती हैं?',
      'उच्च जोखिम टियर के साथ कृषि सलाह क्यों जुड़ी है?',
    ],
    mr: [
      'कोणते कृषी सल्ले दिले जातात?',
      'जास्त जोखमीच्या टियरसोबत कृषी सल्ला का जोडला आहे?',
    ],
  },
};

export const HelpAssistant: React.FC = () => {
  const [isOpen, setIsOpen] = useState(false);
  const [language, setLanguage] = useState<'en' | 'hi' | 'mr'>('en');
  const [messages, setMessages] = useState<Message[]>([]);
  const [inputMessage, setInputMessage] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [activeQuoteId, setActiveQuoteId] = useState<string | undefined>(undefined);
  const [activePolicyId, setActivePolicyId] = useState<string | undefined>(undefined);
  const [isFieldFocused, setIsFieldFocused] = useState(false);

  useEffect(() => {
    const handleFocusIn = (e: FocusEvent) => {
      const target = e.target as HTMLElement;
      if (
        target &&
        (target.tagName === 'INPUT' ||
          target.tagName === 'SELECT' ||
          target.tagName === 'TEXTAREA' ||
          target.isContentEditable)
      ) {
        setIsFieldFocused(true);
      }
    };
    const handleFocusOut = () => {
      setIsFieldFocused(false);
    };
    window.addEventListener('focusin', handleFocusIn);
    window.addEventListener('focusout', handleFocusOut);
    return () => {
      window.removeEventListener('focusin', handleFocusIn);
      window.removeEventListener('focusout', handleFocusOut);
    };
  }, []);

  const location = useLocation();
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  // Check URL query parameters for initial testing/screenshot state
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const helpParam = params.get('help');
    if (helpParam === 'open') {
      setIsOpen(true);
    } else if (helpParam === 'ai') {
      setIsOpen(true);
      setMessages([
        {
          id: 'u-init',
          sender: 'user',
          text: 'How is the gross premium calculated?',
        },
        {
          id: 'a-init',
          sender: 'assistant',
          text:
            'Gross Premium is calculated in two actuarial steps:\n' +
            '- **Expected Loss (Pure Premium)**: Claim Probability × Total Sum Insured × 60% Loss Severity.\n' +
            '- **Gross Premium**: Expected Loss × 1.25 (Commercial Loading of 25.0%).\n\n' +
            'Under the co-financing catalog, funding combines official scheme guidelines (e.g. PMFBY) with proposed sponsor schemes; the farmer share is computed per selected schemes and guideline rules.',
          mode: 'ai',
          sourceEntries: ['premium_formula', 'loading', 'farmer_cap'],
          disclaimer:
            'Explains the app. Does not give financial, legal, or agronomic advice. Area-level index only.',
        },
      ]);
    } else if (helpParam === 'fallback') {
      setIsOpen(true);
      setMessages([
        {
          id: 'u-init-fb',
          sender: 'user',
          text: 'What does the 80% parameter band mean?',
        },
        {
          id: 'a-init-fb',
          sender: 'assistant',
          text:
            '[Help Article (AI unavailable)]:\n' +
            '**80% parameter-uncertainty band**: The 80% parameter-uncertainty band reflects statistical estimation uncertainty in the fitted Cox coefficients across historical data.\n\n' +
            '*Area-level risk only (district x crop).*',
          mode: 'fallback',
          sourceEntries: ['parameter_uncertainty_band'],
          disclaimer:
            'Explains the app. Does not give financial, legal, or agronomic advice. Area-level index only.',
        },
      ]);
    }
  }, []);

  // Auto-scroll to bottom of conversation
  useEffect(() => {
    if (isOpen) {
      messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }
  }, [messages, isOpen, isLoading]);

  // Focus input when opened
  useEffect(() => {
    if (isOpen) {
      setTimeout(() => inputRef.current?.focus(), 150);
    }
  }, [isOpen]);

  // Handle escape key to close
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && isOpen) {
        setIsOpen(false);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen]);

  // Listen to custom 'open-help-assistant' events from other pages (e.g. ApplyQuote)
  useEffect(() => {
    const handleCustomOpen = (e: Event) => {
      const customEvent = e as CustomEvent<{
        message?: string;
        quoteId?: string;
        policyId?: string;
      }>;
      setIsOpen(true);
      if (customEvent.detail?.quoteId) {
        setActiveQuoteId(customEvent.detail.quoteId);
      }
      if (customEvent.detail?.policyId) {
        setActivePolicyId(customEvent.detail.policyId);
      }
      if (customEvent.detail?.message) {
        handleSendMessage(customEvent.detail.message, customEvent.detail.quoteId, customEvent.detail.policyId);
      }
    };

    window.addEventListener('open-help-assistant', handleCustomOpen);
    return () => window.removeEventListener('open-help-assistant', handleCustomOpen);
  }, [language, location.pathname]);

  // Determine route key for starter prompts
  const getRouteKey = (): string => {
    const p = location.pathname;
    if (p.startsWith('/policies')) return 'policies';
    if (p.startsWith('/analysis')) return 'analysis';
    if (p.startsWith('/advisory')) return 'advisory';
    return 'apply';
  };

  const starterQuestions = STARTER_PROMPTS[getRouteKey()]?.[language] || STARTER_PROMPTS.apply[language];

  const handleSendMessage = async (
    textToSend?: string,
    overrideQuoteId?: string,
    overridePolicyId?: string
  ) => {
    const query = (textToSend || inputMessage).trim();
    if (!query || isLoading) return;

    const userMsg: Message = {
      id: `u-${Date.now()}`,
      sender: 'user',
      text: query,
    };

    setMessages((prev) => [...prev, userMsg]);
    if (!textToSend) {
      setInputMessage('');
    }
    setIsLoading(true);
    setErrorMessage(null);

    const qId = overrideQuoteId || activeQuoteId;
    const pId = overridePolicyId || activePolicyId;

    try {
      const resp: AssistantResponse = await postAssistant({
        message: query,
        route: location.pathname,
        audience: location.pathname.startsWith('/analysis') || location.pathname.startsWith('/policies') ? 'insurer' : 'farmer',
        quote_id: qId,
        policy_id: pId,
        language: language,
      });

      const assistantMsg: Message = {
        id: `a-${Date.now()}`,
        sender: 'assistant',
        text: resp.reply,
        mode: resp.mode,
        sourceEntries: resp.source_entries,
        disclaimer: resp.disclaimer,
      };

      setMessages((prev) => [...prev, assistantMsg]);
    } catch (err: any) {
      setErrorMessage(err.message || 'Unable to retrieve answer. Please try again.');
    } finally {
      setIsLoading(false);
    }
  };

  const clearConversation = () => {
    setMessages([]);
    setErrorMessage(null);
  };

  // Plain formatting helper: parses bold **text**, bullet points, and paragraphs
  const renderFormattedText = (rawText: string) => {
    const lines = rawText.split('\n');
    return lines.map((line, idx) => {
      const trimmed = line.trim();
      if (!trimmed) {
        return <div key={idx} className="h-2" />;
      }

      // Check if bullet point
      const isBullet = trimmed.startsWith('- ') || trimmed.startsWith('* ');
      const content = isBullet ? trimmed.substring(2) : trimmed;

      // Parse bold segments
      const parts = content.split(/(\*\*.*?\*\*)/g);
      const renderedParts = parts.map((part, pIdx) => {
        if (part.startsWith('**') && part.endsWith('**')) {
          return (
            <strong key={pIdx} className="font-semibold text-[var(--ink-primary)]">
              {part.slice(2, -2)}
            </strong>
          );
        }
        return part;
      });

      if (isBullet) {
        return (
          <div key={idx} className="flex items-start gap-1.5 ml-2 my-0.5 text-[12px] leading-relaxed">
            <span className="text-[var(--accent-ochre)] font-bold" aria-hidden="true">•</span>
            <span>{renderedParts}</span>
          </div>
        );
      }

      return (
        <p key={idx} className="my-1 text-[12px] leading-relaxed">
          {renderedParts}
        </p>
      );
    });
  };

  return (
    <>
      {/* 1. Collapsed Trigger Button (Bottom-Left in 96px+ gutter on >=1024px; on mobile compact icon-only, shifts to bottom-right when input focused) */}
      {!isOpen && (
        <div
          className={`fixed z-40 no-print transition-all duration-300 ${
            isFieldFocused
              ? 'bottom-4 right-4 lg:bottom-6 lg:left-6'
              : 'bottom-4 left-4 lg:bottom-6 lg:left-6'
          }`}
        >
          <button
            type="button"
            onClick={() => setIsOpen(true)}
            aria-expanded={isOpen}
            aria-controls="help-assistant-panel"
            aria-label="Open AgriRisk Help Assistant"
            className="flex items-center gap-1.5 p-2 lg:px-3 lg:py-2 bg-[var(--bg-surface)] hover:bg-[var(--bg-subtle)] text-[var(--ink-primary)] border-2 border-[var(--accent-ochre)] shadow-md font-sans text-[12px] font-semibold tracking-tight transition-colors focus:outline-none focus:ring-2 focus:ring-[var(--accent-ochre)] rounded-xs"
          >
            <svg
              className="w-4 h-4 text-[var(--accent-ochre)]"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
              aria-hidden="true"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M8.228 9c.549-1.165 2.03-2 3.772-2 2.21 0 4 1.343 4 3 0 1.4-1.278 2.575-3.006 2.907-.542.104-.994.54-.994 1.093m0 3h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
              />
            </svg>
            <span className="hidden lg:inline">Help</span>
          </button>
        </div>
      )}

      {/* 2. Expanded Panel & Mobile Backdrop */}
      {isOpen && (
        <>
          {/* Mobile Backdrop (<640px) */}
          <div
            className="fixed inset-0 bg-black/40 z-40 sm:hidden no-print"
            onClick={() => setIsOpen(false)}
            aria-hidden="true"
          />

          {/* Panel Container */}
          <section
            id="help-assistant-panel"
            role="region"
            aria-label="AgriRisk Help Assistant"
            aria-modal={typeof window !== 'undefined' && window.innerWidth < 640 ? 'true' : 'false'}
            className="fixed inset-x-0 bottom-0 sm:inset-auto sm:bottom-4 sm:left-4 z-50 w-full sm:w-[380px] max-h-[85vh] sm:max-h-[75vh] flex flex-col bg-[var(--bg-surface)] border-t-2 sm:border-2 border-[var(--border-strong)] shadow-xl font-sans no-print"
          >
            {/* Header */}
            <div className="p-3 bg-[var(--bg-surface)] border-b border-[var(--border-ledger)] flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="font-serif font-bold text-[14px] text-[var(--ink-primary)]">Help</span>
                <span className="text-[10px] font-mono uppercase px-1 py-0.5 bg-amber-50 text-amber-900 border border-amber-300 rounded-xs">
                  Simulated Data
                </span>
              </div>

              {/* Controls: Language, Clear, Close */}
              <div className="flex items-center gap-2">
                {/* Language Switcher */}
                <div className="flex items-center border border-[var(--border-ledger)] text-[11px] rounded-xs overflow-hidden">
                  <button
                    type="button"
                    onClick={() => setLanguage('en')}
                    className={`px-1.5 py-0.5 font-mono ${language === 'en' ? 'bg-[var(--ink-primary)] text-white font-bold' : 'bg-white text-[var(--ink-secondary)]'}`}
                    title="English"
                  >
                    EN
                  </button>
                  <button
                    type="button"
                    onClick={() => setLanguage('hi')}
                    className={`px-1.5 py-0.5 font-mono ${language === 'hi' ? 'bg-[var(--ink-primary)] text-white font-bold' : 'bg-white text-[var(--ink-secondary)]'}`}
                    title="हिन्दी"
                  >
                    हिन्दी
                  </button>
                  <button
                    type="button"
                    onClick={() => setLanguage('mr')}
                    className={`px-1.5 py-0.5 font-mono ${language === 'mr' ? 'bg-[var(--ink-primary)] text-white font-bold' : 'bg-white text-[var(--ink-secondary)]'}`}
                    title="मराठी"
                  >
                    मराठी
                  </button>
                </div>

                {/* Clear Conversation */}
                {messages.length > 0 && (
                  <button
                    type="button"
                    onClick={clearConversation}
                    className="text-[11px] text-[var(--ink-tertiary)] hover:text-[var(--ink-primary)] underline px-1"
                    title="Clear conversation"
                  >
                    Clear
                  </button>
                )}

                {/* Close Button */}
                <button
                  type="button"
                  onClick={() => setIsOpen(false)}
                  aria-label="Close help"
                  className="p-1 text-[var(--ink-tertiary)] hover:text-[var(--ink-primary)] focus:outline-none"
                >
                  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              </div>
            </div>

            {/* Explains App / Non-Advice Banner (Mandatory Notice) */}
            <div className="px-3 py-1.5 bg-stone-50 border-b border-[var(--border-ledger)] text-[11px] text-[var(--ink-secondary)] flex items-center justify-between">
              <span>
                {language === 'hi'
                  ? 'ऐप को समझाता है। कोई सलाह नहीं देता।'
                  : language === 'mr'
                  ? 'ॲपचे स्पष्टीकरण देते. सल्ला देत नाही.'
                  : 'Explains the app. Does not give advice.'}
              </span>
              <span className="text-[10px] text-[var(--ink-tertiary)] italic">
                {language !== 'en' ? 'Machine-assisted' : ''}
              </span>
            </div>

            {/* Conversation Messages Body */}
            <div
              className="flex-1 overflow-y-auto p-3 space-y-3 min-h-[220px]"
              aria-live="polite"
              aria-atomic="false"
            >
              {/* Empty State / Starter Questions */}
              {messages.length === 0 && (
                <div className="space-y-3 py-2">
                  <p className="text-[12px] text-[var(--ink-secondary)]">
                    {language === 'hi'
                      ? 'पूछें कि कोई फ़ील्ड, सूत्र, या रिस्क टियर कैसे काम करता है:'
                      : language === 'mr'
                      ? 'कोणतीही संज्ञा, सूत्र किंवा रिस्क टियर कसे कार्य करते ते विचारा:'
                      : 'Ask about any formula, field, tier, or funding rule:'}
                  </p>

                  <div className="space-y-1.5">
                    {starterQuestions.map((q, idx) => (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => handleSendMessage(q)}
                        className="w-full text-left p-2 bg-stone-50 hover:bg-stone-100 border border-[var(--border-ledger)] text-[12px] text-[var(--ink-primary)] font-medium transition-colors"
                      >
                        <span className="text-[var(--accent-ochre)] mr-1.5 font-bold">&rsaquo;</span>
                        {q}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {/* Message History */}
              {messages.map((m) => (
                <div
                  key={m.id}
                  className={`flex flex-col ${m.sender === 'user' ? 'items-end' : 'items-start'}`}
                >
                  <div
                    className={`max-w-[92%] p-2.5 text-[12px] border ${
                      m.sender === 'user'
                        ? 'bg-[var(--ink-primary)] text-white border-[var(--ink-primary)]'
                        : 'bg-[var(--bg-subtle)] text-[var(--ink-primary)] border-[var(--border-ledger)]'
                    }`}
                  >
                    {/* Header badge for assistant messages */}
                    {m.sender === 'assistant' && (
                      <div className="flex items-center justify-between border-b border-[var(--border-ledger)] pb-1 mb-1.5 text-[10px]">
                        <span className="font-mono uppercase font-semibold text-[var(--ink-tertiary)]">
                          {m.mode === 'ai' ? 'AI explanation (grounded)' : 'Help article (AI unavailable)'}
                        </span>
                        {m.sourceEntries && m.sourceEntries.length > 0 && (
                          <div className="flex gap-1">
                            {m.sourceEntries.map((src, i) => (
                              <span key={i} className="font-mono text-[9px] bg-stone-200 px-1 rounded-xs">
                                {src}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    )}

                    {/* Content */}
                    <div>{renderFormattedText(m.text)}</div>

                    {/* Disclaimer */}
                    {m.disclaimer && (
                      <div className="mt-2 pt-1 border-t border-[var(--border-ledger)] text-[10px] text-[var(--ink-tertiary)] italic">
                        {m.disclaimer}
                      </div>
                    )}
                  </div>
                </div>
              ))}

              {/* Loading State */}
              {isLoading && (
                <div className="flex items-center gap-2 p-2 bg-stone-50 border border-[var(--border-ledger)] text-[12px] text-[var(--ink-secondary)]">
                  <span className="inline-block w-3.5 h-3.5 border-2 border-[var(--ink-primary)] border-t-transparent rounded-full animate-spin" />
                  <span>Looking this up...</span>
                </div>
              )}

              {/* Error State */}
              {errorMessage && (
                <div className="p-2 bg-red-50 border border-red-300 text-[11px] text-red-800 space-y-1">
                  <p>{errorMessage}</p>
                  <button
                    type="button"
                    onClick={() => handleSendMessage()}
                    className="font-semibold underline hover:text-black"
                  >
                    Retry
                  </button>
                </div>
              )}

              <div ref={messagesEndRef} />
            </div>

            {/* Input Form */}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSendMessage();
              }}
              className="p-2.5 bg-[var(--bg-surface)] border-t border-[var(--border-ledger)] flex items-center gap-2"
            >
              <input
                ref={inputRef}
                type="text"
                value={inputMessage}
                onChange={(e) => setInputMessage(e.target.value)}
                maxLength={500}
                placeholder={
                  language === 'hi'
                    ? 'पूछें कि किसी फ़ील्ड या सूत्र का क्या अर्थ है...'
                    : language === 'mr'
                    ? 'कोणत्याही फील्ड किंवा सूत्राचा अर्थ विचारा...'
                    : 'Ask what a field, tier, or formula means...'
                }
                disabled={isLoading}
                className="flex-1 px-2.5 py-1.5 bg-[var(--bg-subtle)] border border-[var(--border-ledger)] text-[12px] text-[var(--ink-primary)] focus:outline-none focus:border-[var(--accent-ochre)]"
              />
              <button
                type="submit"
                disabled={isLoading || !inputMessage.trim()}
                className="px-3 py-1.5 bg-[var(--ink-primary)] text-white text-[12px] font-medium hover:bg-stone-800 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              >
                Send
              </button>
            </form>
          </section>
        </>
      )}
    </>
  );
};
