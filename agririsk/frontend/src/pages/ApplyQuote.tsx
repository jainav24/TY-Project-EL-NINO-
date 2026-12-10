import React, { useState, useMemo, useEffect } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router-dom';
import { AppShell } from '../components/AppShell';
import { StatFigure } from '../components/StatFigure';
import { ErrorState } from '../components/ErrorState';
import { useAuth } from '../context/AuthContext';
import { useMeta } from '../context/MetaContext';
import {
  postQuote,
  postIssuePolicy,
  postChat,
  fetchAdvisory,
  fetchEligibleSchemes,
  postFundingQuote,
  createCustomScheme,
  deleteCustomScheme,
} from '../lib/api';
import { classifyEnsoPhase } from '../lib/enso';
import type { ChatResponse } from '../lib/api';
import { computeAmortisation } from '../lib/instalments';
import {
  formatCurrencyPaisa,
  formatPercent,
  formatRatio,
} from '../lib/formatters';

const APPLY_STEPS = [
  'Personal Details',
  'Holding Details',
  'Risk & Premium',
  'Choose Schemes',
  'Funding & Instalments',
] as const;

export const ApplyQuote: React.FC = () => {
  const meta = useMeta();
  const [searchParams, setSearchParams] = useSearchParams();
  const { user, isLoading, login, loginDemo, register, logout, updateUserProfile } = useAuth();

  const paramStep = parseInt(searchParams.get('step') || '1', 10);
  const initialStep: 1 | 2 | 3 | 4 | 5 = (paramStep >= 1 && paramStep <= APPLY_STEPS.length ? paramStep : 1) as any;
  const [currentStep, setCurrentStepState] = useState<1 | 2 | 3 | 4 | 5>(initialStep);

  const setCurrentStep = (step: 1 | 2 | 3 | 4 | 5) => {
    setCurrentStepState(step);
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      next.set('step', String(step));
      return next;
    });
  };

  // Step 1: Personal Details Inputs
  const paramMode = searchParams.get('mode') === 'signin' ? 'signin' : 'create';
  const [authMode, setAuthMode] = useState<'create' | 'signin'>(paramMode);
  const [fullName, setFullName] = useState(user?.name || '');
  const [email, setEmail] = useState(user?.email || '');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [age, setAge] = useState<number | ''>(user?.age ?? '');
  const [gender, setGender] = useState<string>(user?.gender ?? '');
  const [mobile, setMobile] = useState<string>(user?.mobile ?? '');
  const [preferredLanguage, setPreferredLanguage] = useState<string>(user?.preferred_language ?? 'en');
  const [landReference, setLandReference] = useState<string>(user?.land_reference ?? '');
  const [consentGiven, setConsentGiven] = useState<boolean>(!!user?.consent_at);
  const [step1AuthError, setStep1AuthError] = useState<string | null>(null);
  const [isSubmittingStep1, setIsSubmittingStep1] = useState(false);
  const [touched, setTouched] = useState<Record<string, boolean>>({});
  const [submitAttempted, setSubmitAttempted] = useState(false);

  const markTouched = (field: string) => {
    setTouched((prev) => ({ ...prev, [field]: true }));
  };

  const handleSwitchAuthMode = (mode: 'create' | 'signin') => {
    setAuthMode(mode);
    setPassword('');
    setConfirmPassword('');
    setStep1AuthError(null);
    setSubmitAttempted(false);
    setTouched({});
  };

  const isProfileMissingGender = !user?.gender;
  const isProfileMissingMobile = !user?.mobile;
  const isProfileMissingLandRef = !user?.land_reference;
  const isProfileMissingConsent = !user?.consent_at;
  const isProfileComplete = Boolean(
    user &&
    !isProfileMissingGender &&
    !isProfileMissingMobile &&
    !isProfileMissingLandRef &&
    !isProfileMissingConsent
  );

  useEffect(() => {
    if (user) {
      if (user.name && !fullName) setFullName(user.name);
      if (user.email && !email) setEmail(user.email);
      if (user.age && age === '') setAge(user.age);
      if (user.gender && !gender) setGender(user.gender);
      if (user.mobile && !mobile) setMobile(user.mobile);
      if (user.preferred_language && preferredLanguage === 'en') setPreferredLanguage(user.preferred_language);
      if (user.land_reference && !landReference) setLandReference(user.land_reference);
      if (user.consent_at) setConsentGiven(true);
    }
  }, [user]);

  // Step 2: Holding & Cultivation Inputs
  const [district, setDistrict] = useState(meta.districts[0]);
  const [season, setSeason] = useState<'Kharif' | 'Rabi'>((meta.seasons[0] as 'Kharif' | 'Rabi') || 'Kharif');
  const [crop, setCrop] = useState(meta.crops_by_season[meta.seasons[0]]?.[0] || meta.crops[0]);
  const [areaAcres, setAreaAcres] = useState<number>(Number(meta.validation.area_acres.default ?? meta.validation.area_acres.min));
  const [sowingDate, setSowingDate] = useState('');
  const [sumInsuredPerAcre, setSumInsuredPerAcre] = useState<number>(
    Number(meta.validation.sum_insured_per_acre_inr.default ?? meta.validation.sum_insured_per_acre_inr.min)
  );

  // Step 3: Scheme Selection Inputs
  const urlGov = searchParams.get('gov');
  const urlPriv = searchParams.get('priv');
  const [selectedGovSchemeId, setSelectedGovSchemeId] = useState<string | null>(urlGov || null);
  const [selectedPrivateSchemeId, setSelectedPrivateSchemeId] = useState<string | null>(urlPriv || null);
  const [schemeResetNotice, setSchemeResetNotice] = useState<string | null>(null);
  const [seasonNotice, setSeasonNotice] = useState<string | null>(null);

  // Step 4: Financing Customization Inputs
  const [financingInstalments, setFinancingInstalments] = useState<number>(
    Number(meta.validation.instalments.default ?? meta.assumptions.instalment_n_default)
  );
  const [financingRatePct, setFinancingRatePct] = useState<number>(
    Number(meta.validation.interest_rate_pct.default ?? meta.assumptions.instalment_rate_default_pct)
  );

  // Policy Binding & Chat State
  const [issuedPolicyId, setIssuedPolicyId] = useState<string | null>(searchParams.get('policy_id') || null);
  const [chatResponse, setChatResponse] = useState<ChatResponse | null>(null);

  // Valid Crops for currently selected Season
  const validCrops = useMemo(() => {
    return meta.crops_by_season[season] || meta.crops;
  }, [season, meta.crops_by_season, meta.crops]);

  // Fetch eligible schemes catalog from backend
  const {
    data: schemesCatalog,
    refetch: refetchSchemes,
    isLoading: isSchemesLoading,
    isError: isSchemesError,
    error: schemesError,
  } = useQuery({
    queryKey: ['eligibleSchemes', crop, season, district],
    queryFn: () => fetchEligibleSchemes(crop, season, district),
    staleTime: 30000,
  });

  const govOfficial = useMemo(
    () => (schemesCatalog?.official_rules || schemesCatalog?.government || []).filter((s) => s.origin === 'official'),
    [schemesCatalog]
  );
  const govLinked = useMemo(
    () => (schemesCatalog?.government || []).filter((s) => s.origin === 'linked_real'),
    [schemesCatalog]
  );
  const govCustom = useMemo(
    () => (schemesCatalog?.government || []).filter((s) => s.origin === 'user_added'),
    [schemesCatalog]
  );

  const privOfficial = useMemo(
    () => (schemesCatalog?.private || []).filter((s) => s.origin === 'official'),
    [schemesCatalog]
  );
  const privLinked = useMemo(
    () => (schemesCatalog?.private || []).filter((s) => s.origin === 'linked_real'),
    [schemesCatalog]
  );
  const privCustom = useMemo(
    () => (schemesCatalog?.private || []).filter((s) => s.origin === 'user_added'),
    [schemesCatalog]
  );

  const allGovSchemes = useMemo(
    () => [...govOfficial, ...govLinked, ...govCustom],
    [govOfficial, govLinked, govCustom]
  );
  const allPrivSchemes = useMemo(
    () => [...privOfficial, ...privLinked, ...privCustom],
    [privOfficial, privLinked, privCustom]
  );

  const govSelectableCount = useMemo(
    () => (schemesCatalog?.government || []).filter((s) => !s.disabled).length,
    [schemesCatalog]
  );
  const govVerifiedCount = useMemo(
    () => (schemesCatalog?.official_rules || []).filter((s) => s.disabled).length,
    [schemesCatalog]
  );

  const privSelectableCount = useMemo(
    () => (schemesCatalog?.private || []).filter((s) => !s.disabled).length,
    [schemesCatalog]
  );
  const privVerifiedCount = useMemo(
    () => (schemesCatalog?.private || []).filter((s) => s.disabled).length,
    [schemesCatalog]
  );

  // Custom user-added scheme inline form states
  const [isAddingGovScheme, setIsAddingGovScheme] = useState(searchParams.get('add') === 'gov');
  const [govFormName, setGovFormName] = useState('');
  const [govFormShare, setGovFormShare] = useState('');
  const [govFormDesc, setGovFormDesc] = useState('');
  const [govFormError, setGovFormError] = useState<string | null>(null);
  const [isSubmittingGov, setIsSubmittingGov] = useState(false);

  const [isAddingPrivScheme, setIsAddingPrivScheme] = useState(false);
  const [privFormName, setPrivFormName] = useState('');
  const [privFormShare, setPrivFormShare] = useState('');
  const [privFormDesc, setPrivFormDesc] = useState('');
  const [privFormError, setPrivFormError] = useState<string | null>(null);
  const [isSubmittingPriv, setIsSubmittingPriv] = useState(false);

  const handleCreateGovScheme = async (e: React.FormEvent) => {
    e.preventDefault();
    setGovFormError(null);
    const share = parseFloat(govFormShare);
    const minShare = meta.validation.custom_scheme_share_pct.min;
    const maxShare = meta.validation.custom_scheme_share_pct.max;
    if (isNaN(share) || share < minShare || share > maxShare) {
      setGovFormError(`Share percentage must be between ${minShare}% and ${maxShare.toFixed(1)}%.`);
      return;
    }
    setIsSubmittingGov(true);
    try {
      const created = await createCustomScheme({
        name: govFormName.trim(),
        type: 'government',
        share_percent: share,
        description: govFormDesc.trim() || undefined,
        eligible_crops: [],
        eligible_seasons: [],
        eligible_districts: [],
      });
      await refetchSchemes();
      setSelectedGovSchemeId(created.id);
      setIsAddingGovScheme(false);
      setGovFormName('');
      setGovFormShare('');
      setGovFormDesc('');
    } catch (err: any) {
      setGovFormError(err.message || 'Failed to create government scheme');
    } finally {
      setIsSubmittingGov(false);
    }
  };

  const handleCreatePrivScheme = async (e: React.FormEvent) => {
    e.preventDefault();
    setPrivFormError(null);
    const share = parseFloat(privFormShare);
    const minShare = meta.validation.custom_scheme_share_pct.min;
    const maxShare = meta.validation.custom_scheme_share_pct.max;
    if (isNaN(share) || share < minShare || share > maxShare) {
      setPrivFormError(`Share percentage must be between ${minShare}% and ${maxShare.toFixed(1)}%.`);
      return;
    }
    setIsSubmittingPriv(true);
    try {
      const created = await createCustomScheme({
        name: privFormName.trim(),
        type: 'private',
        share_percent: share,
        description: privFormDesc.trim() || undefined,
        eligible_crops: [],
        eligible_seasons: [],
        eligible_districts: [],
      });
      await refetchSchemes();
      setSelectedPrivateSchemeId(created.id);
      setIsAddingPrivScheme(false);
      setPrivFormName('');
      setPrivFormShare('');
      setPrivFormDesc('');
    } catch (err: any) {
      setPrivFormError(err.message || 'Failed to create private scheme');
    } finally {
      setIsSubmittingPriv(false);
    }
  };

  const handleDeleteScheme = async (schemeId: string, type: 'government' | 'private') => {
    try {
      await deleteCustomScheme(schemeId);
      if (type === 'government' && selectedGovSchemeId === schemeId) {
        setSelectedGovSchemeId(null);
      }
      if (type === 'private' && selectedPrivateSchemeId === schemeId) {
        setSelectedPrivateSchemeId(null);
      }
      await refetchSchemes();
    } catch (err: any) {
      alert(err.message || 'Failed to delete custom scheme');
    }
  };

  // Reset ineligible schemes when crop/season changes
  useEffect(() => {
    if (!schemesCatalog) return;
    let reset = false;
    if (selectedGovSchemeId) {
      const isGovValid = schemesCatalog.government.some((s) => s.id === selectedGovSchemeId);
      if (!isGovValid) {
        setSelectedGovSchemeId(null);
        reset = true;
      }
    }
    if (selectedPrivateSchemeId) {
      const isPrivValid = schemesCatalog.private.some((s) => s.id === selectedPrivateSchemeId);
      if (!isPrivValid) {
        setSelectedPrivateSchemeId(null);
        reset = true;
      }
    }
    if (reset) {
      setSchemeResetNotice('Previous scheme selections were reset because they are not eligible for the updated crop or season.');
    }
  }, [crop, season, schemesCatalog, selectedGovSchemeId, selectedPrivateSchemeId]);

  // Handle season change and ensure crop validity
  const handleSeasonChange = (newSeason: 'Kharif' | 'Rabi') => {
    setSeason(newSeason);
    const valid = meta.crops_by_season[newSeason] || meta.crops;
    if (!valid.includes(crop)) {
      setCrop(valid[0]);
    }
    const kw = meta.season_windows.Kharif;
    const rw = meta.season_windows.Rabi;
    if (sowingDate) {
      const parts = sowingDate.split('-');
      if (parts.length >= 2) {
        const m = parseInt(parts[1], 10);
        const isKharif = kw && m >= kw.start_month && m <= kw.end_month;
        const isRabi = rw && (m >= rw.start_month || m <= rw.end_month);
        const derived = isKharif ? 'Kharif' : (isRabi ? 'Rabi' : null);
        if (derived && derived !== newSeason) {
          setSeasonNotice(`Notice: Sowing date ${sowingDate} falls in ${derived} window, but ${newSeason} is selected. The server requires season to match sowing date.`);
        } else {
          setSeasonNotice(null);
        }
      }
    }
  };

  // Handle sowing date change and auto-switch season with visible notice
  const handleSowingDateChange = (newDate: string) => {
    setSowingDate(newDate);
    if (!newDate) {
      setSeasonNotice(null);
      return;
    }
    const kw = meta.season_windows.Kharif;
    const rw = meta.season_windows.Rabi;
    const parts = newDate.split('-');
    if (parts.length >= 2) {
      const m = parseInt(parts[1], 10);
      if (kw && m >= kw.start_month && m <= kw.end_month) {
        if (season !== 'Kharif') {
          setSeason('Kharif');
          const valid = meta.crops_by_season['Kharif'] || meta.crops;
          if (!valid.includes(crop)) {
            setCrop(valid[0]);
          }
          setSeasonNotice(`Season automatically switched to Kharif based on sowing date ${newDate} (Kharif sowing: ${kw.label}).`);
        } else {
          setSeasonNotice(null);
        }
      } else if (rw && (m >= rw.start_month || m <= rw.end_month)) {
        if (season !== 'Rabi') {
          setSeason('Rabi');
          const valid = meta.crops_by_season['Rabi'] || meta.crops;
          if (!valid.includes(crop)) {
            setCrop(valid[0]);
          }
          setSeasonNotice(`Season automatically switched to Rabi based on sowing date ${newDate} (Rabi sowing: ${rw.label}).`);
        } else {
          setSeasonNotice(null);
        }
      } else {
        setSeasonNotice(`Sowing date is outside the Kharif and Rabi windows (${meta.off_season_window_label} is off-season).`);
      }
    }
  };

  // Handle crop change and align season if needed
  const handleCropChange = (newCrop: string) => {
    setCrop(newCrop);
    const kharifCrops = meta.crops_by_season['Kharif'] || [];
    const rabiCrops = meta.crops_by_season['Rabi'] || [];
    if (rabiCrops.includes(newCrop) && !kharifCrops.includes(newCrop)) {
      setSeason('Rabi');
    } else if (!rabiCrops.includes(newCrop) && kharifCrops.includes(newCrop) && season === 'Rabi') {
      setSeason('Kharif');
    }
  };

  // Inline Validation Errors
  // Validation for Step 1: Personal Details
  const step1PersonalErrors = useMemo(() => {
    const errs: Record<string, string> = {};
    if (!user) {
      if (authMode === 'create') {
        if (!fullName.trim() || fullName.trim().length < meta.validation.full_name_len.min) {
          errs.fullName = `Full name must be at least ${meta.validation.full_name_len.min} characters.`;
        } else if (fullName.trim().length > meta.validation.full_name_len.max) {
          errs.fullName = `Full name cannot exceed ${meta.validation.full_name_len.max} characters.`;
        }
        if (!email.trim() || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
          errs.email = 'Please provide a valid email address.';
        }
        if (password.length < meta.validation.password_len.min) {
          errs.password = `Password must be at least ${meta.validation.password_len.min} characters long.`;
        } else if (password.length > meta.validation.password_len.max) {
          errs.password = `Password must not exceed ${meta.validation.password_len.max} characters.`;
        }
        if (password !== confirmPassword) {
          errs.confirmPassword = 'Passwords do not match.';
        }
        if (!gender) {
          errs.gender = 'Please select a gender option.';
        }
        const cleanMob = mobile.trim().replace(/^\+91\s*/, '').replace(/[\s\-]/g, '');
        if (!cleanMob) {
          errs.mobile = 'Mobile number is required.';
        } else if (!/^[6-9]\d{9}$/.test(cleanMob)) {
          errs.mobile = 'Mobile number must be a valid 10-digit Indian number starting with 6, 7, 8, or 9.';
        }
        const cleanLand = landReference.trim();
        if (!cleanLand) {
          errs.landReference = 'Land reference is required (e.g. Gat/Survey number or select tenant holding).';
        } else if (cleanLand !== meta.validation.no_land_record_value && cleanLand.length > meta.validation.land_ref_max_len) {
          errs.landReference = `Land reference cannot exceed ${meta.validation.land_ref_max_len} characters.`;
        }
        if (!consentGiven) {
          errs.consent = 'Demo participation consent is required to proceed.';
        }
      } else {
        // Sign in mode: ONLY email and password
        if (!email.trim()) {
          errs.email = 'Email address is required.';
        } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
          errs.email = 'Please provide a valid email address.';
        }
        if (!password) {
          errs.password = 'Password is required.';
        }
      }
    } else {
      // User is authenticated; validate only missing groups
      if (isProfileMissingGender && !gender) {
        errs.gender = 'Please select a gender option.';
      }
      if (isProfileMissingMobile) {
        const cleanMob = mobile.trim().replace(/^\+91\s*/, '').replace(/[\s\-]/g, '');
        if (!cleanMob) {
          errs.mobile = 'Mobile number is required.';
        } else if (!/^[6-9]\d{9}$/.test(cleanMob)) {
          errs.mobile = 'Mobile number must be a valid 10-digit Indian number starting with 6, 7, 8, or 9.';
        }
      }
      if (isProfileMissingLandRef) {
        const cleanLand = landReference.trim();
        if (!cleanLand) {
          errs.landReference = 'Land reference is required (e.g. Gat/Survey number or select tenant holding).';
        } else if (cleanLand !== meta.validation.no_land_record_value && cleanLand.length > meta.validation.land_ref_max_len) {
          errs.landReference = `Land reference cannot exceed ${meta.validation.land_ref_max_len} characters.`;
        }
      }
      if (isProfileMissingConsent && !consentGiven) {
        errs.consent = 'Demo participation consent is required to proceed.';
      }
    }

    if (age !== '' && (Number(age) < meta.validation.age.min || Number(age) > meta.validation.age.max)) {
      errs.age = `Age must be between ${meta.validation.age.min} and ${meta.validation.age.max}.`;
    }

    return errs;
  }, [
    user,
    authMode,
    fullName,
    email,
    password,
    confirmPassword,
    gender,
    mobile,
    landReference,
    consentGiven,
    age,
    isProfileMissingGender,
    isProfileMissingMobile,
    isProfileMissingLandRef,
    isProfileMissingConsent,
    meta.validation,
  ]);

  const isStep1PersonalValid = Object.keys(step1PersonalErrors).length === 0;

  const shouldShowError = (field: string) => {
    return (touched[field] || submitAttempted) && Boolean(step1PersonalErrors[field]);
  };

  // Validation for Step 2: Holding Details
  const step2HoldingErrors = useMemo(() => {
    const errors: Record<string, string> = {};
    if (!district) errors.district = 'District selection is required.';
    if (!crop) errors.crop = 'Crop variety is required.';
    if (!validCrops.includes(crop)) {
      errors.crop = `Crop '${crop}' is not valid for ${season} season.`;
    }
    const minArea = meta.validation.area_acres.min;
    const maxArea = meta.validation.area_acres.max;
    if (isNaN(areaAcres) || areaAcres < minArea) {
      errors.areaAcres = `Cultivated area must be at least ${minArea} acres.`;
    } else if (areaAcres > maxArea) {
      errors.areaAcres = `Cultivated area cannot exceed ${maxArea} acres.`;
    }
    const minSi = meta.validation.sum_insured_per_acre_inr.min;
    const maxSi = meta.validation.sum_insured_per_acre_inr.max;
    if (isNaN(sumInsuredPerAcre) || sumInsuredPerAcre < minSi || sumInsuredPerAcre > maxSi) {
      errors.sumInsuredPerAcre = `Sum insured per acre must be between ${formatCurrencyPaisa(minSi)} and ${formatCurrencyPaisa(maxSi)}.`;
    }
    if (!sowingDate) {
      errors.sowingDate = 'Sowing date is required.';
    } else {
      const kw = meta.season_windows.Kharif;
      const rw = meta.season_windows.Rabi;
      const parts = sowingDate.split('-');
      if (parts.length >= 2) {
        const m = parseInt(parts[1], 10);
        const inKharif = kw && m >= kw.start_month && m <= kw.end_month;
        const inRabi = rw && (m >= rw.start_month || m <= rw.end_month);
        if (!inKharif && !inRabi) {
          errors.sowingDate = `Sowing date is outside the Kharif and Rabi windows (${meta.off_season_window_label} is off-season).`;
        } else {
          const derived = inKharif ? 'Kharif' : 'Rabi';
          if (derived !== season) {
            errors.sowingDate = `Sowing date falls in ${derived} season, but ${season} is selected. Switch season to ${derived} or pick a ${season} date.`;
          }
        }
      }
    }
    return errors;
  }, [district, crop, season, validCrops, areaAcres, sumInsuredPerAcre, sowingDate, meta.validation, meta.season_windows, meta.off_season_window_label]);

  const isStep2HoldingValid = Object.keys(step2HoldingErrors).length === 0;

  // 1. Quote Mutation (POST /api/quote)
  const quoteMutation = useMutation({
    mutationFn: postQuote,
    onSuccess: () => {
      setIssuedPolicyId(null);
      setChatResponse(null);
      setCurrentStep(3);
    },
  });

  // 2. Policy Issuance Mutation (POST /api/policies)
  const issueMutation = useMutation({
    mutationFn: postIssuePolicy,
    onSuccess: (data) => {
      setIssuedPolicyId(data.policy_id);
    },
  });

  // 3. Explain Quote Mutation (POST /api/chat)
  const chatMutation = useMutation({
    mutationFn: postChat,
    onSuccess: (data) => {
      setChatResponse(data);
    },
  });

  // Quote State (strictly from server quoteMutation; no client fallback sample data)
  const quote = quoteMutation.data;
  const activeQuote = quote || null;
  const displayChatResponse = chatResponse;
  const displayPolicyId = issuedPolicyId;
  const isHighTier = activeQuote?.risk_tier === 3 || activeQuote?.mandatory_advisory === true;

  // Step Guard: Ensure user completes Step 1 (Personal Details) before advancing,
  // and has calculated a quote before viewing Step 3+ (Risk & Premium, Schemes, Funding)
  useEffect(() => {
    if (isLoading) return;
    if (!user || !isProfileComplete) {
      if (currentStep > 1) {
        setCurrentStep(1);
      }
    } else if (!quote && currentStep > 2 && paramStep < 3) {
      setCurrentStep(2);
    }
  }, [isLoading, user, isProfileComplete, quote, currentStep, paramStep]);

  const { data: advisoryData } = useQuery({
    queryKey: ['quoteAdvisory', activeQuote?.district, activeQuote?.crop, activeQuote?.season],
    queryFn: () => fetchAdvisory(activeQuote!.district, activeQuote!.crop, activeQuote!.season),
    enabled: !!activeQuote && isHighTier,
    staleTime: 60000,
  });

  // Debounce scheme IDs with 250ms
  const [debouncedGovSchemeId, setDebouncedGovSchemeId] = useState<string | null>(selectedGovSchemeId);
  const [debouncedPrivateSchemeId, setDebouncedPrivateSchemeId] = useState<string | null>(selectedPrivateSchemeId);

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedGovSchemeId(selectedGovSchemeId);
      setDebouncedPrivateSchemeId(selectedPrivateSchemeId);
    }, 250);
    return () => clearTimeout(timer);
  }, [selectedGovSchemeId, selectedPrivateSchemeId]);

  // Live Server-Side Funding Calculation (Debounced 250ms through TanStack Query key & signal)
  const {
    data: fundingQuote,
    isFetching: isFundingFetching,
    isError: isFundingError,
    refetch: refetchFunding,
  } = useQuery({
    queryKey: [
      'fundingQuote',
      activeQuote?.quote_id,
      debouncedGovSchemeId,
      debouncedPrivateSchemeId,
      areaAcres,
      sumInsuredPerAcre,
    ],
    queryFn: ({ signal }) =>
      postFundingQuote(
        {
          quote_id: activeQuote?.quote_id,
          district: activeQuote!.district,
          crop: activeQuote!.crop,
          season: activeQuote!.season,
          year: activeQuote!.year,
          area_acres: activeQuote!.area_acres,
          sum_insured_per_acre_inr: activeQuote!.sum_insured_per_acre_inr,
          sowing_date: activeQuote!.sowing_date,
          government_scheme_id: debouncedGovSchemeId || undefined,
          private_scheme_id: debouncedPrivateSchemeId || undefined,
        },
        signal,
      ),
    enabled: !!activeQuote && currentStep >= 3,
    placeholderData: (prev) => prev,
  });

  // Active funding split: strictly uses server calculation, fallback to activeQuote.funding
  const activeFunding = useMemo(() => {
    if (fundingQuote) {
      return {
        govt_inr: fundingQuote.government.paise / 100,
        csr_inr: fundingQuote.private.paise / 100,
        cap_topup_inr: fundingQuote.cap_topup.paise / 100,
        farmer_inr: fundingQuote.farmer.paise / 100,
        govt_pct: fundingQuote.government.percent,
        csr_pct: fundingQuote.private.percent,
        cap_topup_pct: fundingQuote.cap_topup.percent,
        farmer_pct: fundingQuote.farmer.percent,
        farmer_capped: fundingQuote.cap_topup.applied,
        cap_enabled: fundingQuote.cap_enabled,
        raw_total_pct: fundingQuote.raw_total_percent,
        adjusted: fundingQuote.adjusted,
        explanation: fundingQuote.explanation,
        gov_name: fundingQuote.government.scheme || fundingQuote.government_scheme?.name,
        priv_name: fundingQuote.private.scheme || fundingQuote.private_scheme?.name,
        centre_inr: fundingQuote.centre_inr,
        state_inr: fundingQuote.state_inr,
        centre_pct: fundingQuote.centre_pct,
        state_pct: fundingQuote.state_pct,
        rule_applied: fundingQuote.rule_applied,
        total_premium_inr: fundingQuote.total_premium_inr,
      };
    }
    if (activeQuote) {
      return {
        govt_inr: activeQuote.funding.govt_inr,
        csr_inr: activeQuote.funding.csr_inr,
        cap_topup_inr: activeQuote.funding.cap_topup_inr ?? 0.0,
        farmer_inr: activeQuote.funding.farmer_inr,
        govt_pct: activeQuote.funding.govt_pct,
        csr_pct: activeQuote.funding.csr_pct,
        cap_topup_pct: activeQuote.funding.cap_topup_pct ?? 0.0,
        farmer_pct: activeQuote.funding.farmer_pct,
        farmer_capped: activeQuote.funding.farmer_capped,
        cap_enabled: activeQuote.funding.cap_enabled ?? false,
        raw_total_pct: activeQuote.funding.raw_total_pct ?? 0.0,
        adjusted: activeQuote.funding.adjusted ?? false,
        explanation: activeQuote.funding.model_note,
        gov_name: activeQuote.funding.government_scheme_name,
        priv_name: activeQuote.funding.private_scheme_name,
        centre_inr: activeQuote.funding.centre_inr,
        state_inr: activeQuote.funding.state_inr,
        centre_pct: activeQuote.funding.centre_pct,
        state_pct: activeQuote.funding.state_pct,
        rule_applied: activeQuote.funding.rule_applied,
        total_premium_inr: activeQuote.funding.total_premium_inr,
      };
    }
    return null;
  }, [fundingQuote, activeQuote]);

  // Calculate dynamic amortisation schedule based on farmer net share
  const dynamicAmortisation = useMemo(() => {
    if (!activeFunding) return null;
    const principal = activeFunding.farmer_inr;
    return computeAmortisation(principal, financingRatePct, financingInstalments);
  }, [activeFunding, financingRatePct, financingInstalments]);

  // Submit Step 1: Personal Details -> Advance to Step 2
  const handleSaveStep1Personal = async (e: React.FormEvent) => {
    e.preventDefault();
    setStep1AuthError(null);
    setSubmitAttempted(true);

    if (!isStep1PersonalValid) {
      const firstKey = Object.keys(step1PersonalErrors)[0];
      const fieldIdMap: Record<string, string> = {
        fullName: 'applicant-name',
        email: 'applicant-email',
        password: 'applicant-password',
        confirmPassword: 'applicant-confirm-password',
        gender: 'applicant-gender',
        mobile: 'applicant-mobile',
        landReference: 'applicant-land-ref',
        consent: 'applicant-consent',
        age: 'applicant-age',
      };
      const targetId = fieldIdMap[firstKey];
      if (targetId) {
        document.getElementById(targetId)?.focus();
      }
      return;
    }

    setIsSubmittingStep1(true);
    try {
      if (!user) {
        if (authMode === 'create') {
          const cleanMob = mobile.trim().replace(/^\+91\s*/, '').replace(/[\s\-]/g, '');
          await register({
            name: fullName.trim(),
            email: email.trim().toLowerCase(),
            password,
            confirm_password: confirmPassword,
            consent: consentGiven,
            role: 'farmer',
            age: age !== '' ? Number(age) : null,
            gender: gender,
            mobile: cleanMob,
            preferred_language: preferredLanguage,
            land_reference: landReference.trim(),
          });
          try {
            await updateUserProfile({
              name: fullName.trim(),
              age: age !== '' ? Number(age) : null,
              gender: gender,
              mobile: cleanMob,
              preferred_language: preferredLanguage,
              land_reference: landReference.trim(),
              consent: consentGiven,
            });
          } catch {
            // Already saved atomically on register
          }
          setCurrentStep(2);
        } else {
          // Sign in mode: submit ONLY email and password
          try {
            const loggedInUser = await login({
              email: email.trim().toLowerCase(),
              password,
            });
            const isComplete = Boolean(
              loggedInUser.consent_at &&
              loggedInUser.gender &&
              loggedInUser.mobile &&
              loggedInUser.land_reference
            );
            if (isComplete) {
              setCurrentStep(2);
            }
          } catch (loginErr: any) {
            setStep1AuthError('Email or password is incorrect.');
          }
        }
      } else {
        // Authenticated user completing missing profile fields
        const cleanMob = (mobile || user.mobile || '').trim().replace(/^\+91\s*/, '').replace(/[\s\-]/g, '');
        await updateUserProfile({
          name: fullName.trim() || user.name,
          age: age !== '' ? Number(age) : user.age,
          gender: gender || user.gender || '',
          mobile: cleanMob,
          preferred_language: preferredLanguage || user.preferred_language || 'en',
          land_reference: (landReference || user.land_reference || '').trim(),
          consent: consentGiven || Boolean(user.consent_at),
        });
        setCurrentStep(2);
      }
    } catch (err: any) {
      if (!step1AuthError) {
        setStep1AuthError(err.message || 'Failed to authenticate or save profile.');
      }
    } finally {
      setIsSubmittingStep1(false);
    }
  };

  const handleQuickDemoSignIn = async () => {
    setIsSubmittingStep1(true);
    setStep1AuthError(null);
    try {
      await loginDemo();
      setCurrentStep(2);
    } catch (err: any) {
      setStep1AuthError(err.message || 'Failed to sign in as demo farmer.');
    } finally {
      setIsSubmittingStep1(false);
    }
  };

  // Submit Step 2: Holding Details -> Calculate Quote & Advance to Step 3
  const handleCalculateQuote = (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!user || !isProfileComplete) {
      setCurrentStep(1);
      return;
    }
    if (!isStep2HoldingValid) return;
    const sowingYear = sowingDate ? parseInt(sowingDate.split('-')[0]) || 2026 : 2026;
    quoteMutation.mutate({
      district,
      crop,
      season,
      area_acres: Number(areaAcres),
      sum_insured_per_acre_inr: Number(sumInsuredPerAcre),
      financing_term_instalments: Number(financingInstalments),
      sowing_date: sowingDate,
      year: sowingYear,
    });
  };

  // Trigger Help Assistant Quote Explanation
  const handleExplainQuote = () => {
    if (!quote) return;
    window.dispatchEvent(
      new CustomEvent('open-help-assistant', {
        detail: {
          message: 'How was my quote and risk tier calculated?',
          quoteId: quote.quote_id,
        },
      })
    );
  };

  // Dynamic season and year derived from selected sowing date or locked quote
  const derivedSeasonAndYear = useMemo(() => {
    if (quote?.season && quote?.year) {
      return `${quote.season} ${quote.year}`;
    }
    if (!sowingDate) return meta.climate_banner.default_season_label;
    const parts = sowingDate.split('-');
    const y = parts[0] || meta.climate_banner.default_season_label.split(' ')[1] || '';
    const m = parseInt(parts[1] || '0', 10);
    const kw = meta.season_windows.Kharif;
    const s = kw && m >= kw.start_month && m <= kw.end_month ? 'Kharif' : 'Rabi';
    return `${s} ${y}`;
  }, [quote, sowingDate, meta.climate_banner.default_season_label, meta.season_windows]);

  return (
    <AppShell
      season={derivedSeasonAndYear}
      ensoPhase={quote?.enso_phase}
      oniAnomaly={quote?.observed_oni_at_inception}
      oniPeriod={quote?.oni_period}
      modelVersion={quote?.model_version}
    >
      <div className="space-y-6">
        {/* Archival Opening Sentence (Strictly Plain Language, No Marketing) */}
        <p className="text-[14px] text-[var(--ink-secondary)] leading-relaxed border-b border-[var(--border-ledger)] pb-3">
          AgriRisk AI evaluates area-level crop survival hazard under observed Pacific climate anomalies to quote actuarially sound premiums, funding shares, and instalment schedules without individual risk rating or refusal of cover.
        </p>

        {schemeResetNotice && (
          <div className="p-3 bg-amber-50 border border-amber-300 text-[12px] text-amber-900 flex items-center justify-between">
            <span>{schemeResetNotice}</span>
            <button
              type="button"
              onClick={() => setSchemeResetNotice(null)}
              className="text-[11px] underline font-medium hover:text-black ml-3"
            >
              Dismiss
            </button>
          </div>
        )}

        {/* 5-Step Decision Indicator & Navigation Breadcrumbs */}
        <nav aria-label="Quote workflow steps" className="bg-[var(--bg-surface)] border border-[var(--border-ledger)] p-3">
          <div className="flex flex-wrap items-center justify-between gap-3 text-[13px]">
            <ol className="flex items-center gap-2 sm:gap-3 flex-wrap">
              {/* Step 1 Indicator */}
              <li className="flex items-center gap-1.5 sm:gap-2">
                <button
                  type="button"
                  onClick={() => setCurrentStep(1)}
                  className={`flex items-center gap-1.5 px-2.5 py-1 rounded-xs transition-colors ${
                    currentStep === 1
                      ? 'bg-[var(--ink-primary)] text-white font-bold'
                      : 'bg-[var(--bg-subtle)] text-[var(--ink-primary)] font-medium hover:bg-stone-200'
                  }`}
                >
                  <span className="font-mono text-[11px] font-bold">1</span>
                  <span>Personal Details</span>
                </button>
                <span className="text-[var(--border-strong)]" aria-hidden="true">&rarr;</span>
              </li>

              {/* Step 2 Indicator */}
              <li className="flex items-center gap-1.5 sm:gap-2">
                <button
                  type="button"
                  onClick={() => user && isProfileComplete && setCurrentStep(2)}
                  disabled={!user || !isProfileComplete}
                  className={`flex items-center gap-1.5 px-2.5 py-1 rounded-xs transition-colors ${
                    currentStep === 2
                      ? 'bg-[var(--ink-primary)] text-white font-bold'
                      : user && isProfileComplete
                      ? 'bg-[var(--bg-subtle)] text-[var(--ink-primary)] font-medium hover:bg-stone-200'
                      : 'text-[var(--ink-tertiary)] font-normal cursor-not-allowed opacity-60'
                  }`}
                >
                  <span className="font-mono text-[11px] font-bold">2</span>
                  <span>Holding Details</span>
                </button>
                <span className="text-[var(--border-strong)]" aria-hidden="true">&rarr;</span>
              </li>

              {/* Step 3 Indicator */}
              <li className="flex items-center gap-1.5 sm:gap-2">
                <button
                  type="button"
                  onClick={() => user && isProfileComplete && quote && setCurrentStep(3)}
                  disabled={!user || !isProfileComplete || !quote}
                  className={`flex items-center gap-1.5 px-2.5 py-1 rounded-xs transition-colors ${
                    currentStep === 3
                      ? 'bg-[var(--ink-primary)] text-white font-bold'
                      : user && isProfileComplete && quote
                      ? 'bg-[var(--bg-subtle)] text-[var(--ink-primary)] font-medium hover:bg-stone-200'
                      : 'text-[var(--ink-tertiary)] font-normal cursor-not-allowed opacity-60'
                  }`}
                >
                  <span className="font-mono text-[11px] font-bold">3</span>
                  <span>Risk &amp; Premium</span>
                </button>
                <span className="text-[var(--border-strong)]" aria-hidden="true">&rarr;</span>
              </li>

              {/* Step 4 Indicator */}
              <li className="flex items-center gap-1.5 sm:gap-2">
                <button
                  type="button"
                  onClick={() => user && isProfileComplete && quote && setCurrentStep(4)}
                  disabled={!user || !isProfileComplete || !quote}
                  className={`flex items-center gap-1.5 px-2.5 py-1 rounded-xs transition-colors ${
                    currentStep === 4
                      ? 'bg-[var(--ink-primary)] text-white font-bold'
                      : user && isProfileComplete && quote
                      ? 'bg-[var(--bg-subtle)] text-[var(--ink-primary)] font-medium hover:bg-stone-200'
                      : 'text-[var(--ink-tertiary)] font-normal cursor-not-allowed opacity-60'
                  }`}
                >
                  <span className="font-mono text-[11px] font-bold">4</span>
                  <span>Choose Schemes</span>
                </button>
                <span className="text-[var(--border-strong)]" aria-hidden="true">&rarr;</span>
              </li>

              {/* Step 5 Indicator */}
              <li className="flex items-center">
                <button
                  type="button"
                  onClick={() => user && isProfileComplete && quote && setCurrentStep(5)}
                  disabled={!user || !isProfileComplete || !quote}
                  className={`flex items-center gap-1.5 px-2.5 py-1 rounded-xs transition-colors ${
                    currentStep === 5
                      ? 'bg-[var(--ink-primary)] text-white font-bold'
                      : user && isProfileComplete && quote
                      ? 'bg-[var(--bg-subtle)] text-[var(--ink-primary)] font-medium hover:bg-stone-200'
                      : 'text-[var(--ink-tertiary)] font-normal cursor-not-allowed opacity-60'
                  }`}
                >
                  <span className="font-mono text-[11px] font-bold">5</span>
                  <span>Funding &amp; Instalments</span>
                </button>
              </li>
            </ol>

            {/* Step Breadcrumb Context Note */}
            <span className="text-[11px] font-mono uppercase text-[var(--ink-tertiary)]">
              Decision Step {currentStep} of {APPLY_STEPS.length}
            </span>
          </div>
        </nav>

        {/* =========================================================================
            STEP 1: PERSONAL DETAILS & ACCOUNT
            ========================================================================= */}
        {currentStep === 1 && (
          <div className="max-w-2xl mx-auto bg-[var(--bg-surface)] p-5 border border-[var(--border-ledger)] space-y-5">
            <div>
              <h2 className="font-serif font-semibold text-[16px] mb-1 text-[var(--ink-primary)]">
                Step 1: Personal Details &amp; Applicant Registration
              </h2>
              <p className="text-[12px] text-[var(--ink-secondary)]">
                Register or sign in with your applicant details. All demographic information is strictly isolated from actuarial risk calculations.
              </p>
            </div>

            {/* Banner */}
            <div className="p-3 bg-amber-50 border border-amber-300 text-amber-900 rounded-xs text-[12px] font-medium flex items-center gap-2">
              <span className="font-mono text-[14px]">⚠️</span>
              <span>Demonstration only. Use test details and do not reuse a real password.</span>
            </div>

            {/* Quick Demo Farmer Sign-In Card */}
            {!user && (
              <div className="p-3.5 bg-emerald-50 border border-emerald-300 rounded-xs flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-[12px]">
                <div>
                  <span className="font-bold text-emerald-950 block">⚡ Quick Demo Farmer Profile</span>
                  <span className="text-emerald-800">
                    Sign in instantly using the <strong>{meta.demo_account_label}</strong> (verified demo profile &amp; consent).
                  </span>
                </div>
                <button
                  type="button"
                  onClick={handleQuickDemoSignIn}
                  disabled={isSubmittingStep1}
                  className="py-1.5 px-3 bg-emerald-800 text-white font-medium rounded-xs hover:bg-emerald-900 transition-colors whitespace-nowrap self-start sm:self-auto disabled:opacity-50"
                >
                  {isSubmittingStep1 ? 'Signing in...' : 'Sign In as Demo Farmer →'}
                </button>
              </div>
            )}

            {/* Authentication / Server Error */}
            {step1AuthError && (
              <div role="alert" className="p-3 bg-red-50 border border-[var(--hazard-critical)] text-[var(--hazard-critical)] rounded-xs text-[12px] flex items-center gap-2 font-medium">
                <span aria-hidden="true">⚠</span>
                <span>{step1AuthError}</span>
              </div>
            )}

            {/* Error Summary Box on Submit */}
            {submitAttempted && Object.keys(step1PersonalErrors).length > 0 && (
              <div
                role="alert"
                className="p-3 bg-red-50 border border-[var(--hazard-critical)] text-[var(--hazard-critical)] rounded-xs text-[12px] space-y-1"
              >
                <div className="font-bold flex items-center gap-1.5">
                  <span aria-hidden="true">⚠</span>
                  <span>Please correct the following errors before continuing:</span>
                </div>
                <ul className="list-disc list-inside space-y-0.5 pl-1">
                  {Object.entries(step1PersonalErrors).map(([key, msg]) => (
                    <li key={key}>{msg}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* ── CASE A: User is Signed In ── */}
            {user ? (
              <div className="space-y-5">
                <div className="p-4 bg-white border border-[var(--border-ledger)] space-y-3">
                  <div className="flex items-center justify-between">
                    <div>
                      <span className="text-[11px] uppercase font-mono text-[var(--ink-tertiary)] block">Active Session</span>
                      <span className="font-medium text-[var(--ink-primary)] text-[14px]">
                        Signed in as <strong>{user.name}</strong> ({user.email})
                      </span>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="text-[11px] font-mono uppercase px-2 py-0.5 bg-emerald-100 text-emerald-800 rounded-xs">
                        Authenticated
                      </span>
                      <button
                        type="button"
                        onClick={async () => {
                          await logout();
                          handleSwitchAuthMode('signin');
                        }}
                        className="text-[12px] text-red-700 hover:underline"
                      >
                        Sign out
                      </button>
                    </div>
                  </div>
                  {isProfileComplete ? (
                    <div className="pt-3 border-t border-[var(--border-ledger)] flex items-center justify-between">
                      <span className="text-[12px] text-[var(--ink-secondary)]">Your profile and demo consent are complete.</span>
                      <button
                        type="button"
                        onClick={() => setCurrentStep(2)}
                        className="py-2.5 px-6 bg-[var(--ink-primary)] text-white hover:bg-stone-800 font-medium text-[13px] rounded-xs transition-colors flex items-center gap-2"
                      >
                        <span>Continue to Holding Details</span>
                        <span>&rarr;</span>
                      </button>
                    </div>
                  ) : (
                    <div className="p-2.5 bg-amber-50 border border-amber-300 text-amber-900 rounded-xs text-[12px]">
                      <strong>Profile details required:</strong> Please complete the missing profile fields below before proceeding to Step 2.
                    </div>
                  )}
                </div>

                {!isProfileComplete && (
                  <form onSubmit={handleSaveStep1Personal} className="space-y-5 text-[13px]">
                    {/* Show ONLY missing groups */}
                    {(isProfileMissingGender || isProfileMissingMobile) && (
                      <div className="border border-[var(--border-ledger)] p-4 space-y-4 bg-[var(--bg-subtle)]">
                        <h3 className="font-serif font-bold text-[14px] text-[var(--ink-primary)] border-b border-[var(--border-ledger)] pb-2">
                          B. Applicant Demographic Profile
                        </h3>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                          <div>
                            <label htmlFor="applicant-gender" className="block text-[11px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                              Gender <span className="text-red-600">*</span>
                            </label>
                            <select
                              id="applicant-gender"
                              value={gender}
                              onChange={(e) => setGender(e.target.value)}
                              onBlur={() => markTouched('gender')}
                              aria-invalid={shouldShowError('gender')}
                              aria-describedby={shouldShowError('gender') ? 'applicant-gender-error' : undefined}
                              className="w-full bg-white border border-[var(--border-ledger)] px-3 py-2 text-[13px]"
                            >
                              <option value="">Select gender...</option>
                              {meta.validation.genders.map((gOpt) => (
                                <option key={gOpt} value={gOpt}>{gOpt}</option>
                              ))}
                            </select>
                            {shouldShowError('gender') && (
                              <p id="applicant-gender-error" className="text-[11px] text-[var(--hazard-critical)] mt-1 font-medium flex items-center gap-1">
                                <span aria-hidden="true">⚠</span>
                                <span>{step1PersonalErrors.gender}</span>
                              </p>
                            )}
                          </div>

                          <div>
                            <div className="flex justify-between items-center mb-1">
                              <label htmlFor="applicant-mobile" className="text-[11px] font-medium uppercase text-[var(--ink-tertiary)]">
                                Mobile Number <span className="text-red-600">*</span>
                              </label>
                              <span className="text-[10px] font-mono text-[var(--ink-tertiary)]">Not verified</span>
                            </div>
                            <input
                              id="applicant-mobile"
                              type="tel"
                              maxLength={14}
                              value={mobile}
                              onChange={(e) => setMobile(e.target.value)}
                              onBlur={() => markTouched('mobile')}
                              aria-invalid={shouldShowError('mobile')}
                              aria-describedby={shouldShowError('mobile') ? 'applicant-mobile-error' : undefined}
                              placeholder="10 digits or +91 followed by 10 digits"
                              className="w-full bg-white border border-[var(--border-ledger)] px-3 py-2 text-[13px] font-mono"
                            />
                            <p className="text-[10px] text-[var(--ink-tertiary)] mt-1">Not verified; research demo only</p>
                            {shouldShowError('mobile') && (
                              <p id="applicant-mobile-error" className="text-[11px] text-[var(--hazard-critical)] mt-1 font-medium flex items-center gap-1">
                                <span aria-hidden="true">⚠</span>
                                <span>{step1PersonalErrors.mobile}</span>
                              </p>
                            )}
                          </div>
                        </div>
                      </div>
                    )}

                    {isProfileMissingLandRef && (
                      <div className="border border-[var(--border-ledger)] p-4 space-y-3 bg-[var(--bg-subtle)]">
                        <h3 className="font-serif font-bold text-[14px] text-[var(--ink-primary)] border-b border-[var(--border-ledger)] pb-2">
                          C. Land Reference Identifier
                        </h3>
                        <div>
                          <div className="flex justify-between items-center mb-1">
                            <label htmlFor="applicant-land-ref" className="text-[11px] font-medium uppercase text-[var(--ink-tertiary)]">
                              Land Gat / Survey Reference <span className="text-red-600">*</span>
                            </label>
                            <span className="text-[10px] text-[var(--ink-tertiary)]">Max {meta.validation.land_ref_max_len} chars</span>
                          </div>
                          <input
                            id="applicant-land-ref"
                            type="text"
                            maxLength={meta.validation.land_ref_max_len}
                            value={landReference}
                            onChange={(e) => setLandReference(e.target.value)}
                            onBlur={() => markTouched('landReference')}
                            aria-invalid={shouldShowError('landReference')}
                            aria-describedby={shouldShowError('landReference') ? 'applicant-land-ref-error' : undefined}
                            placeholder="e.g. Gat / Survey Reference No."
                            className="w-full bg-white border border-[var(--border-ledger)] px-3 py-2 text-[13px]"
                          />
                          <label className="flex items-center gap-2 mt-2 text-[12px] text-[var(--ink-secondary)] cursor-pointer">
                            <input
                              type="checkbox"
                              checked={landReference === meta.validation.no_land_record_value}
                              onChange={(e) => {
                                if (e.target.checked) {
                                  setLandReference(meta.validation.no_land_record_value);
                                } else {
                                  setLandReference('');
                                }
                                markTouched('landReference');
                              }}
                              className="h-3.5 w-3.5 border-[var(--border-ledger)]"
                            />
                            <span>{meta.validation.no_land_record_value}</span>
                          </label>
                          {shouldShowError('landReference') && (
                            <p id="applicant-land-ref-error" className="text-[11px] text-[var(--hazard-critical)] mt-1 font-medium flex items-center gap-1">
                              <span aria-hidden="true">⚠</span>
                              <span>{step1PersonalErrors.landReference}</span>
                            </p>
                          )}
                        </div>
                      </div>
                    )}

                    {isProfileMissingConsent && (
                      <div className="border border-[var(--border-ledger)] p-4 space-y-3 bg-[var(--bg-subtle)]">
                        <h3 className="font-serif font-bold text-[14px] text-[var(--ink-primary)] border-b border-[var(--border-ledger)] pb-2">
                          D. Demo Participation &amp; Consent (v1.0)
                        </h3>
                        <label className="flex items-start gap-2.5 pt-1 cursor-pointer">
                          <input
                            id="applicant-consent"
                            type="checkbox"
                            checked={consentGiven}
                            onChange={(e) => {
                              setConsentGiven(e.target.checked);
                              markTouched('consent');
                            }}
                            aria-invalid={shouldShowError('consent')}
                            aria-describedby={shouldShowError('consent') ? 'applicant-consent-error' : undefined}
                            className="mt-1 h-4 w-4 border-[var(--border-ledger)]"
                          />
                          <span className="text-[12px] text-[var(--ink-primary)] font-medium">
                            I agree to the demo terms and data processing conditions in consent/v1.0.md. <span className="text-red-600">*</span>
                          </span>
                        </label>
                        {shouldShowError('consent') && (
                          <p id="applicant-consent-error" className="text-[11px] text-[var(--hazard-critical)] font-medium flex items-center gap-1">
                            <span aria-hidden="true">⚠</span>
                            <span>{step1PersonalErrors.consent}</span>
                          </p>
                        )}
                      </div>
                    )}

                    <div className="pt-4 border-t border-[var(--border-ledger)] flex items-center justify-end">
                      <button
                        type="submit"
                        disabled={isSubmittingStep1}
                        className="py-2.5 px-6 bg-[var(--ink-primary)] text-white hover:bg-stone-800 font-medium text-[13px] rounded-xs transition-colors flex items-center gap-2 disabled:opacity-50"
                      >
                        {isSubmittingStep1 ? (
                          <>
                            <span className="inline-block w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                            <span>Saving Profile...</span>
                          </>
                        ) : (
                          <>
                            <span>Save Profile &amp; Continue</span>
                            <span>&rarr;</span>
                          </>
                        )}
                      </button>
                    </div>
                  </form>
                )}
              </div>
            ) : (
              /* ── CASE B: User is NOT Signed In ── */
              <div className="space-y-4">
                {/* Mode Selector */}
                <div className="flex items-center justify-between border-b border-[var(--border-ledger)] pb-2">
                  <h3 className="font-serif font-bold text-[14px] text-[var(--ink-primary)]">
                    {authMode === 'signin' ? 'Sign In' : 'A. Account Credentials'}
                  </h3>
                  <div className="flex items-center gap-2 text-[12px]">
                    <button
                      type="button"
                      onClick={() => handleSwitchAuthMode('create')}
                      className={`px-2 py-0.5 rounded-xs ${authMode === 'create' ? 'bg-[var(--ink-primary)] text-white font-bold' : 'text-[var(--ink-secondary)]'}`}
                    >
                      Create account
                    </button>
                    <span>|</span>
                    <button
                      type="button"
                      onClick={() => handleSwitchAuthMode('signin')}
                      className={`px-2 py-0.5 rounded-xs ${authMode === 'signin' ? 'bg-[var(--ink-primary)] text-white font-bold' : 'text-[var(--ink-secondary)]'}`}
                    >
                      Sign in
                    </button>
                  </div>
                </div>

                {authMode === 'signin' ? (
                  /* ── Sign In Mode: ONLY email, password, sign in button, switch link ── */
                  <form onSubmit={handleSaveStep1Personal} className="space-y-4 text-[13px]">
                    <div className="border border-[var(--border-ledger)] p-5 space-y-4 bg-[var(--bg-subtle)]">
                      <div>
                        <label htmlFor="applicant-email" className="block text-[11px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                          Email Address <span className="text-red-600">*</span>
                        </label>
                        <input
                          id="applicant-email"
                          type="email"
                          value={email}
                          onChange={(e) => setEmail(e.target.value)}
                          onBlur={() => markTouched('email')}
                          aria-invalid={shouldShowError('email')}
                          aria-describedby={shouldShowError('email') ? 'applicant-email-error' : undefined}
                          placeholder="farmer@example.com"
                          className="w-full bg-white border border-[var(--border-ledger)] px-3 py-2 text-[13px] font-mono"
                        />
                        {shouldShowError('email') && (
                          <p id="applicant-email-error" className="text-[11px] text-[var(--hazard-critical)] mt-1 font-medium flex items-center gap-1">
                            <span aria-hidden="true">⚠</span>
                            <span>{step1PersonalErrors.email}</span>
                          </p>
                        )}
                      </div>

                      <div>
                        <div className="flex justify-between items-center mb-1">
                          <label htmlFor="applicant-password" className="text-[11px] font-medium uppercase text-[var(--ink-tertiary)]">
                            Password <span className="text-red-600">*</span>
                          </label>
                          <button
                            type="button"
                            onClick={() => setShowPassword(!showPassword)}
                            className="text-[11px] text-[var(--ink-secondary)] hover:underline"
                          >
                            {showPassword ? 'Hide' : 'Show'}
                          </button>
                        </div>
                        <input
                          id="applicant-password"
                          type={showPassword ? 'text' : 'password'}
                          value={password}
                          onChange={(e) => setPassword(e.target.value)}
                          onBlur={() => markTouched('password')}
                          aria-invalid={shouldShowError('password')}
                          aria-describedby={shouldShowError('password') ? 'applicant-password-error' : undefined}
                          placeholder="Enter your password"
                          className="w-full bg-white border border-[var(--border-ledger)] px-3 py-2 text-[13px] font-mono"
                        />
                        {shouldShowError('password') && (
                          <p id="applicant-password-error" className="text-[11px] text-[var(--hazard-critical)] mt-1 font-medium flex items-center gap-1">
                            <span aria-hidden="true">⚠</span>
                            <span>{step1PersonalErrors.password}</span>
                          </p>
                        )}
                      </div>
                    </div>

                    <div className="pt-2 flex items-center justify-between">
                      <button
                        type="button"
                        onClick={() => handleSwitchAuthMode('create')}
                        className="text-[12px] text-[var(--ink-secondary)] hover:underline hover:text-[var(--ink-primary)]"
                      >
                        Need an account? Create account
                      </button>
                      <button
                        type="submit"
                        disabled={isSubmittingStep1}
                        className="py-2.5 px-6 bg-[var(--ink-primary)] text-white hover:bg-stone-800 font-medium text-[13px] rounded-xs transition-colors flex items-center gap-2 disabled:opacity-50"
                      >
                        {isSubmittingStep1 ? (
                          <>
                            <span className="inline-block w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                            <span>Signing in...</span>
                          </>
                        ) : (
                          <>
                            <span>Sign in</span>
                            <span>&rarr;</span>
                          </>
                        )}
                      </button>
                    </div>
                  </form>
                ) : (
                  /* ── Create Account Mode: full registration form ── */
                  <form onSubmit={handleSaveStep1Personal} className="space-y-6 text-[13px]">
                    {/* Section A: Account */}
                    <div className="border border-[var(--border-ledger)] p-4 space-y-4 bg-[var(--bg-subtle)]">
                      <div>
                        <label htmlFor="applicant-name" className="block text-[11px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                          Full Legal Name <span className="text-red-600">*</span>
                        </label>
                        <input
                          id="applicant-name"
                          type="text"
                          value={fullName}
                          onChange={(e) => setFullName(e.target.value)}
                          onBlur={() => markTouched('fullName')}
                          aria-invalid={shouldShowError('fullName')}
                          aria-describedby={shouldShowError('fullName') ? 'applicant-name-error' : undefined}
                          placeholder="e.g. Full Name"
                          className="w-full bg-white border border-[var(--border-ledger)] px-3 py-2 text-[13px]"
                        />
                        {shouldShowError('fullName') && (
                          <p id="applicant-name-error" className="text-[11px] text-[var(--hazard-critical)] mt-1 font-medium flex items-center gap-1">
                            <span aria-hidden="true">⚠</span>
                            <span>{step1PersonalErrors.fullName}</span>
                          </p>
                        )}
                        <p className="text-[11px] text-[var(--ink-tertiary)] mt-1">Accepts full Unicode letters and marks (including Devanagari).</p>
                      </div>

                      <div>
                        <label htmlFor="applicant-email" className="block text-[11px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                          Email Address <span className="text-red-600">*</span>
                        </label>
                        <input
                          id="applicant-email"
                          type="email"
                          value={email}
                          onChange={(e) => setEmail(e.target.value)}
                          onBlur={() => markTouched('email')}
                          aria-invalid={shouldShowError('email')}
                          aria-describedby={shouldShowError('email') ? 'applicant-email-error' : undefined}
                          placeholder="farmer@example.com"
                          className="w-full bg-white border border-[var(--border-ledger)] px-3 py-2 text-[13px] font-mono"
                        />
                        {shouldShowError('email') && (
                          <p id="applicant-email-error" className="text-[11px] text-[var(--hazard-critical)] mt-1 font-medium flex items-center gap-1">
                            <span aria-hidden="true">⚠</span>
                            <span>{step1PersonalErrors.email}</span>
                          </p>
                        )}
                      </div>

                      <div className="space-y-3">
                        <div>
                          <div className="flex justify-between items-center mb-1">
                            <label htmlFor="applicant-password" className="text-[11px] font-medium uppercase text-[var(--ink-tertiary)]">
                              Password ({meta.validation.password_len.min}-{meta.validation.password_len.max} chars) <span className="text-red-600">*</span>
                            </label>
                            <button
                              type="button"
                              onClick={() => setShowPassword(!showPassword)}
                              className="text-[11px] text-[var(--ink-secondary)] hover:underline"
                            >
                              {showPassword ? 'Hide' : 'Show'}
                            </button>
                          </div>
                          <input
                            id="applicant-password"
                            type={showPassword ? 'text' : 'password'}
                            value={password}
                            onChange={(e) => setPassword(e.target.value)}
                            onBlur={() => markTouched('password')}
                            aria-invalid={shouldShowError('password')}
                            aria-describedby={shouldShowError('password') ? 'applicant-password-error' : undefined}
                            className="w-full bg-white border border-[var(--border-ledger)] px-3 py-2 text-[13px] font-mono"
                          />
                          {shouldShowError('password') && (
                            <p id="applicant-password-error" className="text-[11px] text-[var(--hazard-critical)] mt-1 font-medium flex items-center gap-1">
                              <span aria-hidden="true">⚠</span>
                              <span>{step1PersonalErrors.password}</span>
                            </p>
                          )}
                        </div>

                        <div>
                          <label htmlFor="applicant-confirm-password" className="block text-[11px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                            Confirm Password <span className="text-red-600">*</span>
                          </label>
                          <input
                            id="applicant-confirm-password"
                            type={showPassword ? 'text' : 'password'}
                            value={confirmPassword}
                            onChange={(e) => setConfirmPassword(e.target.value)}
                            onBlur={() => markTouched('confirmPassword')}
                            aria-invalid={shouldShowError('confirmPassword')}
                            aria-describedby={shouldShowError('confirmPassword') ? 'applicant-confirm-password-error' : undefined}
                            className="w-full bg-white border border-[var(--border-ledger)] px-3 py-2 text-[13px] font-mono"
                          />
                          {shouldShowError('confirmPassword') && (
                            <p id="applicant-confirm-password-error" className="text-[11px] text-[var(--hazard-critical)] mt-1 font-medium flex items-center gap-1">
                              <span aria-hidden="true">⚠</span>
                              <span>{step1PersonalErrors.confirmPassword}</span>
                            </p>
                          )}
                        </div>

                        <div className="text-[11px] text-[var(--ink-tertiary)] space-y-0.5 pt-1">
                          <p className={password.length >= meta.validation.password_len.min && password.length <= meta.validation.password_len.max ? 'text-emerald-700 font-medium' : ''}>
                            {password.length >= meta.validation.password_len.min && password.length <= meta.validation.password_len.max ? '✓' : '○'} Length between {meta.validation.password_len.min} and {meta.validation.password_len.max} characters
                          </p>
                          <p className={password && password === confirmPassword ? 'text-emerald-700 font-medium' : ''}>
                            {password && password === confirmPassword ? '✓' : '○'} Passwords match
                          </p>
                        </div>
                      </div>
                    </div>

                    {/* Section B: Profile */}
                    <div className="border border-[var(--border-ledger)] p-4 space-y-4 bg-[var(--bg-subtle)]">
                      <h3 className="font-serif font-bold text-[14px] text-[var(--ink-primary)] border-b border-[var(--border-ledger)] pb-2">
                        B. Applicant Demographic Profile
                      </h3>

                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                        <div>
                          <label htmlFor="applicant-age" className="block text-[11px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                            Age ({meta.validation.age.min}–{meta.validation.age.max} years)
                          </label>
                          <input
                            id="applicant-age"
                            type="number"
                            min={meta.validation.age.min}
                            max={meta.validation.age.max}
                            value={age}
                            onChange={(e) => setAge(e.target.value === '' ? '' : parseInt(e.target.value, 10))}
                            onBlur={() => markTouched('age')}
                            aria-invalid={shouldShowError('age')}
                            aria-describedby={shouldShowError('age') ? 'applicant-age-error' : undefined}
                            placeholder={`e.g. ${meta.validation.age.min}`}
                            className="w-full bg-white border border-[var(--border-ledger)] px-3 py-2 text-[13px] font-mono"
                          />
                          {shouldShowError('age') && (
                            <p id="applicant-age-error" className="text-[11px] text-[var(--hazard-critical)] mt-1 font-medium flex items-center gap-1">
                              <span aria-hidden="true">⚠</span>
                              <span>{step1PersonalErrors.age}</span>
                            </p>
                          )}
                        </div>

                        <div>
                          <label htmlFor="applicant-gender" className="block text-[11px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                            Gender <span className="text-red-600">*</span>
                          </label>
                          <select
                            id="applicant-gender"
                            value={gender}
                            onChange={(e) => setGender(e.target.value)}
                            onBlur={() => markTouched('gender')}
                            aria-invalid={shouldShowError('gender')}
                            aria-describedby={shouldShowError('gender') ? 'applicant-gender-error' : undefined}
                            className="w-full bg-white border border-[var(--border-ledger)] px-3 py-2 text-[13px]"
                          >
                            <option value="">Select gender...</option>
                            {meta.validation.genders.map((gOpt) => (
                              <option key={gOpt} value={gOpt}>{gOpt}</option>
                            ))}
                          </select>
                          {shouldShowError('gender') && (
                            <p id="applicant-gender-error" className="text-[11px] text-[var(--hazard-critical)] mt-1 font-medium flex items-center gap-1">
                              <span aria-hidden="true">⚠</span>
                              <span>{step1PersonalErrors.gender}</span>
                            </p>
                          )}
                        </div>

                        <div>
                          <div className="flex justify-between items-center mb-1">
                            <label htmlFor="applicant-mobile" className="text-[11px] font-medium uppercase text-[var(--ink-tertiary)]">
                              Mobile Number <span className="text-red-600">*</span>
                            </label>
                            <span className="text-[10px] font-mono text-[var(--ink-tertiary)]">Not verified</span>
                          </div>
                          <input
                            id="applicant-mobile"
                            type="tel"
                            maxLength={14}
                            value={mobile}
                            onChange={(e) => setMobile(e.target.value)}
                            onBlur={() => markTouched('mobile')}
                            aria-invalid={shouldShowError('mobile')}
                            aria-describedby={shouldShowError('mobile') ? 'applicant-mobile-error' : undefined}
                            placeholder="10 digits or +91 followed by 10 digits"
                            className="w-full bg-white border border-[var(--border-ledger)] px-3 py-2 text-[13px] font-mono"
                          />
                          <p className="text-[10px] text-[var(--ink-tertiary)] mt-1">Not verified; research demo only</p>
                          {shouldShowError('mobile') && (
                            <p id="applicant-mobile-error" className="text-[11px] text-[var(--hazard-critical)] mt-1 font-medium flex items-center gap-1">
                              <span aria-hidden="true">⚠</span>
                              <span>{step1PersonalErrors.mobile}</span>
                            </p>
                          )}
                        </div>

                        <div>
                          <label htmlFor="applicant-lang" className="block text-[11px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                            Preferred Language
                          </label>
                          <select
                            id="applicant-lang"
                            value={preferredLanguage}
                            onChange={(e) => setPreferredLanguage(e.target.value)}
                            className="w-full bg-white border border-[var(--border-ledger)] px-3 py-2 text-[13px]"
                          >
                            <option value="en">English</option>
                            <option value="hi">Hindi (हिंदी)</option>
                            <option value="mr">Marathi (मराठी)</option>
                          </select>
                        </div>
                      </div>
                    </div>

                    {/* Section C: Land Reference */}
                    <div className="border border-[var(--border-ledger)] p-4 space-y-3 bg-[var(--bg-subtle)]">
                      <h3 className="font-serif font-bold text-[14px] text-[var(--ink-primary)] border-b border-[var(--border-ledger)] pb-2">
                        C. Land Reference Identifier
                      </h3>
                      <div>
                        <div className="flex justify-between items-center mb-1">
                          <label htmlFor="applicant-land-ref" className="text-[11px] font-medium uppercase text-[var(--ink-tertiary)]">
                            Land Gat / Survey Reference <span className="text-red-600">*</span>
                          </label>
                          <span className="text-[10px] text-[var(--ink-tertiary)]">Max {meta.validation.land_ref_max_len} chars</span>
                        </div>
                        <input
                          id="applicant-land-ref"
                          type="text"
                          maxLength={meta.validation.land_ref_max_len}
                          value={landReference}
                          onChange={(e) => setLandReference(e.target.value)}
                          onBlur={() => markTouched('landReference')}
                          aria-invalid={shouldShowError('landReference')}
                          aria-describedby={shouldShowError('landReference') ? 'applicant-land-ref-error' : undefined}
                          placeholder="e.g. Gat / Survey Reference No."
                          className="w-full bg-white border border-[var(--border-ledger)] px-3 py-2 text-[13px]"
                        />
                        <label className="flex items-center gap-2 mt-2 text-[12px] text-[var(--ink-secondary)] cursor-pointer">
                          <input
                            type="checkbox"
                            checked={landReference === meta.validation.no_land_record_value}
                            onChange={(e) => {
                              if (e.target.checked) {
                                setLandReference(meta.validation.no_land_record_value);
                              } else {
                                setLandReference('');
                              }
                              markTouched('landReference');
                            }}
                            className="h-3.5 w-3.5 border-[var(--border-ledger)]"
                          />
                          <span>{meta.validation.no_land_record_value}</span>
                        </label>
                        {shouldShowError('landReference') && (
                          <p id="applicant-land-ref-error" className="text-[11px] text-[var(--hazard-critical)] mt-1 font-medium flex items-center gap-1">
                            <span aria-hidden="true">⚠</span>
                            <span>{step1PersonalErrors.landReference}</span>
                          </p>
                        )}
                      </div>
                    </div>

                    {/* Section D: Consent */}
                    <div className="border border-[var(--border-ledger)] p-4 space-y-3 bg-[var(--bg-subtle)]">
                      <h3 className="font-serif font-bold text-[14px] text-[var(--ink-primary)] border-b border-[var(--border-ledger)] pb-2">
                        D. Demo Participation &amp; Consent (v1.0)
                      </h3>
                      <div className="p-3 bg-white border border-[var(--border-ledger)] text-[12px] text-[var(--ink-secondary)] space-y-2 max-h-36 overflow-y-auto leading-relaxed">
                        <p>
                          <strong>Research Demonstration:</strong> AgriRisk AI is an academic research project demonstrating actuarial survival analysis and PMFBY co-financing for agricultural insurance in Maharashtra. No legally binding commercial policy is issued.
                        </p>
                        <p>
                          <strong>Data Isolation:</strong> Full legal name, age, gender, and land reference are strictly isolated from actuarial pricing and never influence hazard multipliers or premiums.
                        </p>
                      </div>
                      <label className="flex items-start gap-2.5 pt-1 cursor-pointer">
                        <input
                          id="applicant-consent"
                          type="checkbox"
                          checked={consentGiven}
                          onChange={(e) => {
                            setConsentGiven(e.target.checked);
                            markTouched('consent');
                          }}
                          aria-invalid={shouldShowError('consent')}
                          aria-describedby={shouldShowError('consent') ? 'applicant-consent-error' : undefined}
                          className="mt-1 h-4 w-4 border-[var(--border-ledger)]"
                        />
                        <span className="text-[12px] text-[var(--ink-primary)] font-medium">
                          I agree to the demo terms and data processing conditions in consent/v1.0.md. <span className="text-red-600">*</span>
                        </span>
                      </label>
                      {shouldShowError('consent') && (
                        <p id="applicant-consent-error" className="text-[11px] text-[var(--hazard-critical)] font-medium flex items-center gap-1">
                          <span aria-hidden="true">⚠</span>
                          <span>{step1PersonalErrors.consent}</span>
                        </p>
                      )}
                    </div>

                    {/* Identity Verification Plain Line */}
                    <p className="text-[12px] text-[var(--ink-tertiary)] italic">
                      Identity verification (Aadhaar, PAN) is not part of this demo.
                    </p>

                    {/* Actions */}
                    <div className="pt-4 border-t border-[var(--border-ledger)] flex items-center justify-end">
                      <button
                        type="submit"
                        disabled={isSubmittingStep1}
                        className="py-2.5 px-6 bg-[var(--ink-primary)] text-white hover:bg-stone-800 font-medium text-[13px] rounded-xs transition-colors flex items-center gap-2 disabled:opacity-50"
                      >
                        {isSubmittingStep1 ? (
                          <>
                            <span className="inline-block w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                            <span>Creating Account &amp; Saving Profile...</span>
                          </>
                        ) : (
                          <>
                            <span>Create Account &amp; Continue</span>
                            <span>&rarr;</span>
                          </>
                        )}
                      </button>
                    </div>
                  </form>
                )}
              </div>
            )}
          </div>
        )}

        {/* =========================================================================
            STEP 2: DETAILS & INPUTS (FORMER STEP 1)
            ========================================================================= */}
        {currentStep === 2 && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* Form Container (Left 7 Cols) */}
            <div className="lg:col-span-7 bg-[var(--bg-surface)] p-5 border border-[var(--border-ledger)]">
              <h2 className="font-serif font-semibold text-[16px] mb-1 text-[var(--ink-primary)]">
                Step 2: Holding &amp; Inception Parameters
              </h2>
              <p className="text-[12px] text-[var(--ink-secondary)] mb-5">
                Specify the notified area unit, crop cycle, and insured scale of finance. All inputs are evaluated at inception.
              </p>

              {(!user || !isProfileComplete) && (
                <div role="alert" className="mb-5 p-4 bg-amber-50 border border-amber-300 rounded-xs text-[13px] text-amber-900 space-y-2">
                  <div className="font-bold flex items-center gap-2">
                    <span aria-hidden="true">⚠️</span>
                    <span>Applicant Registration Required</span>
                  </div>
                  <p className="text-[12px] text-amber-800">
                    A registered applicant profile with demographic details and research consent is required before generating an actuarial underwriting quote.
                  </p>
                  <button
                    type="button"
                    onClick={() => setCurrentStep(1)}
                    className="py-1.5 px-3.5 bg-[var(--ink-primary)] text-white text-[12px] font-medium rounded-xs hover:bg-stone-800 transition-colors inline-flex items-center gap-1.5 cursor-pointer"
                  >
                    <span>&larr; Complete Step 1: Personal Details</span>
                  </button>
                </div>
              )}

              {quoteMutation.isError && (
                <div className="mb-5">
                  <ErrorState
                    title="Quotation Failed"
                    message={
                      quoteMutation.error?.message?.includes('PROFILE_REQUIRED')
                        ? 'Profile registration, demographic details, and demo consent on Step 1 are required before generating an underwriting quote.'
                        : (quoteMutation.error?.message || 'Unable to compute survival rating for the specified parameters.')
                    }
                    onRetry={
                      quoteMutation.error?.message?.includes('PROFILE_REQUIRED')
                        ? () => setCurrentStep(1)
                        : handleCalculateQuote
                    }
                  />
                  {quoteMutation.error?.message?.includes('PROFILE_REQUIRED') && (
                    <div className="mt-2 text-center">
                      <button
                        type="button"
                        onClick={() => setCurrentStep(1)}
                        className="text-[12px] text-[var(--ink-primary)] underline font-medium hover:text-black"
                      >
                        &larr; Return to Step 1 to Register or Sign In
                      </button>
                    </div>
                  )}
                </div>
              )}

              <form onSubmit={handleCalculateQuote} className="space-y-4 text-[13px]">
                {/* 1. District Selection (First Form Field) */}
                <div>
                  <label htmlFor="quote-district" className="block text-[11px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                    District (Notified Area Unit)
                  </label>
                  <select
                    id="quote-district"
                    value={district}
                    onChange={(e) => setDistrict(e.target.value)}
                    className="w-full bg-[var(--bg-subtle)] border border-[var(--border-ledger)] px-3 py-2 text-[13px] font-medium"
                  >
                    {meta.districts.map((d) => (
                      <option key={d} value={d}>{d}</option>
                    ))}
                  </select>
                  {step2HoldingErrors.district && (
                    <p className="text-[11px] text-[var(--hazard-critical)] mt-1 font-medium">{step2HoldingErrors.district}</p>
                  )}
                </div>

                {/* 2. Season Selector */}
                <div>
                  <span className="block text-[11px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                    Agricultural Season
                  </span>
                  <div className="grid grid-cols-2 gap-2">
                    <button
                      type="button"
                      onClick={() => handleSeasonChange('Kharif')}
                      className={`py-2 px-3 text-center border text-[13px] font-medium transition-colors ${
                        season === 'Kharif'
                          ? 'bg-[var(--ink-primary)] text-white border-[var(--ink-primary)] font-bold'
                          : 'bg-[var(--bg-subtle)] text-[var(--ink-secondary)] border-[var(--border-ledger)] hover:bg-stone-100'
                      }`}
                    >
                      Kharif (Monsoon Cycle)
                    </button>
                    <button
                      type="button"
                      onClick={() => handleSeasonChange('Rabi')}
                      className={`py-2 px-3 text-center border text-[13px] font-medium transition-colors ${
                        season === 'Rabi'
                          ? 'bg-[var(--ink-primary)] text-white border-[var(--ink-primary)] font-bold'
                          : 'bg-[var(--bg-subtle)] text-[var(--ink-secondary)] border-[var(--border-ledger)] hover:bg-stone-100'
                      }`}
                    >
                      Rabi (Post-Monsoon Cycle)
                    </button>
                  </div>
                </div>

                {/* 3. Crop Selection (Filtered to valid crops only) */}
                <div>
                  <label htmlFor="quote-crop" className="block text-[11px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                    Crop Variety (Valid for {district} in {season})
                  </label>
                  <select
                    id="quote-crop"
                    value={crop}
                    onChange={(e) => handleCropChange(e.target.value)}
                    className="w-full bg-[var(--bg-subtle)] border border-[var(--border-ledger)] px-3 py-2 text-[13px] font-medium"
                  >
                    {validCrops.map((c) => (
                      <option key={c} value={c}>{c}</option>
                    ))}
                  </select>
                  {step2HoldingErrors.crop && (
                    <p className="text-[11px] text-[var(--hazard-critical)] mt-1 font-medium">{step2HoldingErrors.crop}</p>
                  )}
                </div>

                {/* 4. Cultivated Area in Acres & Sum Insured per Acre */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label htmlFor="quote-area" className="block text-[11px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                      Cultivated Area (Acres)
                    </label>
                    <input
                      id="quote-area"
                      type="number"
                      step="0.5"
                      min={meta.validation.area_acres.min}
                      max={meta.validation.area_acres.max}
                      value={Number.isNaN(areaAcres) ? '' : areaAcres}
                      onChange={(e) => {
                        const val = e.target.value;
                        setAreaAcres(val === '' ? (NaN as any) : parseFloat(val));
                      }}
                      className="w-full bg-[var(--bg-subtle)] border border-[var(--border-ledger)] px-3 py-2 text-[13px] font-mono"
                    />
                    {step2HoldingErrors.areaAcres && (
                      <p className="text-[11px] text-[var(--hazard-critical)] mt-1 font-medium">{step2HoldingErrors.areaAcres}</p>
                    )}
                  </div>

                  <div>
                    <label htmlFor="quote-si-acre" className="block text-[11px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                      Sum Insured per Acre (₹)
                    </label>
                    <input
                      id="quote-si-acre"
                      type="number"
                      step="5000"
                      min={meta.validation.sum_insured_per_acre_inr.min}
                      max={meta.validation.sum_insured_per_acre_inr.max}
                      value={Number.isNaN(sumInsuredPerAcre) ? '' : sumInsuredPerAcre}
                      onChange={(e) => {
                        const val = e.target.value;
                        setSumInsuredPerAcre(val === '' ? (NaN as any) : parseFloat(val));
                      }}
                      className="w-full bg-[var(--bg-subtle)] border border-[var(--border-ledger)] px-3 py-2 text-[13px] font-mono"
                    />
                    {step2HoldingErrors.sumInsuredPerAcre && (
                      <p className="text-[11px] text-[var(--hazard-critical)] mt-1 font-medium">{step2HoldingErrors.sumInsuredPerAcre}</p>
                    )}
                  </div>
                </div>

                {/* 5. Inception Sowing Date */}
                <div>
                  <label htmlFor="quote-sowing-date" className="block text-[11px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                    Sowing Date (Policy Inception Anchor)
                  </label>
                  <input
                    id="quote-sowing-date"
                    type="date"
                    value={sowingDate}
                    onChange={(e) => handleSowingDateChange(e.target.value)}
                    className="w-full bg-[var(--bg-subtle)] border border-[var(--border-ledger)] px-3 py-2 text-[13px] font-mono"
                  />
                  {step2HoldingErrors.sowingDate && (
                    <p className="text-[11px] text-[var(--hazard-critical)] mt-1 font-medium">{step2HoldingErrors.sowingDate}</p>
                  )}
                  {seasonNotice && (
                    <div className="mt-2 p-2.5 bg-blue-50 border border-blue-200 text-blue-900 rounded-xs text-[11px] flex items-center gap-2">
                      <span aria-hidden="true">ℹ️</span>
                      <span>{seasonNotice}</span>
                    </div>
                  )}
                  <p className="text-[11px] text-[var(--ink-tertiary)] mt-1">
                    Select the planned or actual sowing date (Kharif: {meta.season_windows.Kharif?.label}, Rabi: {meta.season_windows.Rabi?.label}). Prospective quotes allow dates up to {meta.sowing_window_limits.max_days_ahead} days ahead.
                  </p>
                </div>

                {/* Form Action */}
                <div className="pt-4 border-t border-[var(--border-ledger)] flex items-center justify-between">
                  <button
                    type="button"
                    onClick={() => setCurrentStep(1)}
                    className="text-[13px] text-[var(--ink-secondary)] hover:text-black underline"
                  >
                    &larr; Back to Personal Details
                  </button>

                  <div className="flex items-center gap-4">
                    <div className="text-[12px] text-[var(--ink-secondary)] hidden sm:block">
                      Sum Insured: <strong className="tabular-nums font-mono font-semibold">{formatCurrencyPaisa((Number.isNaN(areaAcres) ? 0 : areaAcres) * (Number.isNaN(sumInsuredPerAcre) ? 0 : sumInsuredPerAcre))}</strong>
                    </div>

                    <button
                      type="submit"
                      disabled={!user || !isProfileComplete || !isStep2HoldingValid || quoteMutation.isPending}
                      className="py-2.5 px-6 bg-[var(--ink-primary)] text-white hover:bg-stone-800 font-medium text-[13px] rounded-xs transition-colors flex items-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
                    >
                      {quoteMutation.isPending ? (
                        <>
                          <span className="inline-block w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                          <span>Evaluating Survival Model...</span>
                        </>
                      ) : !user || !isProfileComplete ? (
                        <>
                          <span>Step 1 Profile Required</span>
                          <span>&rarr;</span>
                        </>
                      ) : (
                        <>
                          <span>Calculate Quote &amp; Risk Tier</span>
                          <span>&rarr;</span>
                        </>
                      )}
                    </button>
                  </div>
                </div>
              </form>
            </div>

            {/* Inception Climate Metadata Card */}
            <div className="lg:col-span-5 space-y-4">
              <aside
                aria-label="Observed Pacific Climate at Inception"
                className="bg-[var(--bg-surface)] p-5 border border-[var(--border-ledger)] space-y-3"
              >
                <div className="flex items-center justify-between border-b border-[var(--border-ledger)] pb-2.5">
                  <h3 className="font-serif font-semibold text-[15px] text-[var(--ink-primary)]">
                    Inception Climate Baseline
                  </h3>
                  <span className="text-[10px] font-mono uppercase px-2 py-0.5 bg-[var(--bg-subtle)] text-[var(--ink-secondary)] border border-[var(--border-ledger)] rounded-xs">
                    Observed CPC Data
                  </span>
                </div>

                <div className="p-3 bg-[var(--bg-subtle)] border border-[var(--border-ledger)] space-y-2">
                  <div className="flex justify-between items-baseline">
                    <span className="text-[11px] uppercase font-medium text-[var(--ink-tertiary)]">Latest Observed ONI:</span>
                    <span className="text-[18px] font-bold font-mono text-[var(--ink-primary)] tabular-nums">
                      {quote
                        ? `${quote.observed_oni_at_inception >= 0 ? '+' : ''}${quote.observed_oni_at_inception.toFixed(2)} °C`
                        : `${meta.climate_banner.latest_observed_oni >= 0 ? '+' : ''}${meta.climate_banner.latest_observed_oni.toFixed(2)} °C`}
                    </span>
                  </div>
                  <div className="flex justify-between items-baseline text-[12px]">
                    <span className="text-[var(--ink-tertiary)]">Observation Month:</span>
                    <span
                      className="font-medium text-[var(--ink-primary)] cursor-help border-b border-dotted border-[var(--border-strong)]"
                      title={quote?.oni_period_note || 'Antecedent complete month before sowing'}
                    >
                      {quote?.oni_period && quote?.oni_period_months
                        ? `${quote.oni_period} (${quote.oni_period_months})`
                        : (quote?.oni_period || `${meta.climate_banner.latest_observed_oni_period} (${meta.climate_banner.latest_observed_oni_status})`)}
                    </span>
                  </div>
                  <div className="flex justify-between items-baseline text-[12px]">
                    <span className="text-[var(--ink-tertiary)]">ENSO Inception State:</span>
                    <span className="font-medium text-[var(--ink-primary)]">
                      {quote?.enso_phase || (quote ? classifyEnsoPhase(quote.observed_oni_at_inception, meta.climate_banner.enso_el_nino_threshold, meta.climate_banner.enso_la_nina_threshold) : meta.climate_banner.current_enso_phase)}
                    </span>
                  </div>
                </div>

                <div className="text-[12px] text-[var(--ink-secondary)] space-y-2 leading-relaxed">
                  <p>
                    <strong>Area-Level Inception Rule:</strong> Pricing is derived strictly from observed Pacific sea-surface temperature anomalies prior to sowing.
                  </p>
                  <p className="text-[11px] text-[var(--ink-tertiary)]">
                    * If sowing is in the future, the model anchors on the latest published NOAA CPC rolling quarterly anomaly and states it explicitly. Mid-season forecasts never alter locked terms.
                  </p>
                </div>
              </aside>

              <div className="p-4 bg-stone-50 border border-[var(--border-ledger)] text-[12px] text-[var(--ink-secondary)]">
                <span className="font-semibold text-[var(--ink-primary)] block mb-1">Design rule: Cover is never refused</span>
                Insurance cover is guaranteed across all {meta.districts.length} {meta.pilot_state} pilot districts. Higher hazard holdings receive elevated pricing tiers and agronomic extension advisories, never refusal of underwriting.
              </div>
            </div>
          </div>
        )}

        {/* Missing quote notice when navigating directly to Step 3+ */}
        {currentStep >= 3 && !activeQuote && (
          <div className="max-w-2xl mx-auto">
            <ErrorState
              title="No Active Server Quote"
              message="Complete Step 2 (Holding Details) to compute risk probabilities and premium terms from the server before viewing this step."
              onRetry={() => setCurrentStep(2)}
            />
          </div>
        )}

        {/* =========================================================================
            STEP 3: RISK & ACTUARIAL PREMIUM
            ========================================================================= */}
        {currentStep === 3 && activeQuote && (() => {
          const step3Quote = activeQuote;
          return (
          <div className="max-w-4xl mx-auto space-y-6">
            <div className="bg-[var(--bg-surface)] p-6 border border-[var(--border-ledger)] space-y-6">
                {/* Header & Risk Tier Marker */}
                {step3Quote.is_backtest && (
                  <div className="p-3 bg-amber-50 border border-amber-300 text-amber-900 rounded-xs flex items-center justify-between text-[13px] font-medium">
                    <div className="flex items-center gap-2">
                      <span className="font-mono" aria-hidden="true">⚠️</span>
                      <span><strong>{step3Quote.backtest_label || 'Backtest, not issuable'}</strong> &mdash; This quote uses historical antecedent climate observations and cannot be issued as a live policy.</span>
                    </div>
                    <span className="text-[11px] font-mono uppercase px-2 py-0.5 bg-amber-200/60 rounded-xs">
                      Historical Audit
                    </span>
                  </div>
                )}
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-[var(--border-ledger)]">
                  <div>
                    <div className="flex items-center gap-3">
                      <h2 className="font-serif font-semibold text-[18px] text-[var(--ink-primary)]">
                        Step 3: Actuarial Survival Risk &amp; Gross Premium
                      </h2>
                    <span className="text-[11px] font-mono px-2 py-0.5 bg-emerald-50 text-emerald-800 border border-emerald-200 rounded-xs">
                      Quote valid for {step3Quote.quote_validity_days ?? meta.quote_validity_days} days
                    </span>
                  </div>
                  <p className="text-[13px] text-[var(--ink-secondary)] mt-0.5">
                    Evaluated for <strong>{step3Quote.area_acres} acres</strong> of <strong>{step3Quote.crop}</strong> in <strong>{step3Quote.district}</strong> ({step3Quote.season} {step3Quote.year}).
                  </p>
                </div>

                {/* Tier in words PLUS Marker (Never colour alone) */}
                <div className="flex items-center gap-2">
                  <div
                    className={`px-3 py-1.5 rounded-xs border flex items-center gap-2 ${
                      step3Quote.risk_tier === 1
                        ? 'bg-emerald-50 border-emerald-300 text-emerald-900 font-bold'
                        : step3Quote.risk_tier === 2
                        ? 'bg-amber-50 border-[var(--accent-ochre)] text-[var(--accent-ochre-dark)] font-bold'
                        : 'bg-red-50 border-[var(--hazard-critical)] text-[var(--hazard-critical)] font-bold'
                    }`}
                  >
                    <span className="font-mono text-[14px]" aria-hidden="true">
                      {step3Quote.risk_tier === 1 ? '●' : step3Quote.risk_tier === 2 ? '▲' : '⚠️'}
                    </span>
                    <span className="text-[13px] uppercase tracking-wide">
                      Tier {step3Quote.risk_tier}: {step3Quote.risk_tier_label}
                    </span>
                    <span className="text-[11px] font-mono text-[var(--ink-secondary)] border-l border-stone-300 pl-2">
                      {formatRatio(step3Quote.relative_risk_multiplier ?? step3Quote.relative_hazard_multiplier)} Risk Multiplier
                    </span>
                  </div>
                </div>
              </div>

              {/* Stat Figures Grid */}
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                <StatFigure
                  label="Claim Trigger Probability"
                  value={formatPercent(step3Quote.claim_prob_pct)}
                  subValue="Point Estimate"
                  isSimulated
                />
                <StatFigure
                  label={`${meta.assumptions.parameter_uncertainty_band_pct}% Parameter Band`}
                  value={`${step3Quote.claim_prob_parameter_uncertainty_interval[0]}% – ${step3Quote.claim_prob_parameter_uncertainty_interval[1]}%`}
                  subValue="Coefficient Covariance"
                  isSimulated
                  assumptionNote="Reflects uncertainty in the model coefficients only. It does not include uncertainty in severity, loading or the model itself."
                />
                <StatFigure
                  label="Expected Loss (Burn Cost)"
                  value={formatCurrencyPaisa(step3Quote.expected_loss_inr)}
                  isAssumption
                  assumptionNote="Assumed average loss on a claim trigger. Not based on payout data."
                />
                <StatFigure
                  label="Gross Commercial Premium"
                  value={formatCurrencyPaisa(step3Quote.gross_premium_inr)}
                  isAssumption
                  assumptionNote={`Loading assumption: ${(step3Quote.loading_factor != null ? step3Quote.loading_factor * 100 : meta.assumptions.loading_pct).toFixed(1)}% actuarial loading`}
                />
              </div>

              {/* Dual ONI & Neutral Counterfactual Disclosure Panel */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 p-3 bg-[var(--bg-subtle)] border border-[var(--border-ledger)] text-[12px]">
                <div>
                  <span className="font-semibold text-[var(--ink-primary)] block mb-0.5">ONI (legacy index, NOAA CPC):</span>
                  <div className="space-y-1 font-mono text-[11px] text-[var(--ink-secondary)]">
                    <div>Latest observed ONI: <strong className="text-[var(--ink-primary)]">{step3Quote.latest_observed_oni != null ? `${step3Quote.latest_observed_oni >= 0 ? '+' : ''}${step3Quote.latest_observed_oni.toFixed(2)} °C (${step3Quote.latest_observed_oni_period || step3Quote.oni_period || 'N/A'})` : 'Not available'}</strong></div>
                    <div>ONI used by the model: <strong className="text-[var(--ink-primary)]">{step3Quote.model_oni_value != null ? `${step3Quote.model_oni_value >= 0 ? '+' : ''}${step3Quote.model_oni_value.toFixed(2)} °C (${step3Quote.model_oni_period || 'N/A'})` : 'Not available'}</strong></div>
                  </div>
                </div>
                <div className="border-t md:border-t-0 md:border-l border-[var(--border-ledger)] md:pl-3 pt-2 md:pt-0">
                  <span className="font-semibold text-[var(--ink-primary)] block mb-0.5">Counterfactual Neutral Baseline:</span>
                  <div className="text-[11px] text-[var(--ink-secondary)]">
                    Claim probability at ONI 0.0 °C: <strong className="font-mono text-[var(--ink-primary)]">{step3Quote.neutral_baseline_claim_prob_pct ?? (step3Quote as any).claim_prob_neutral ?? 'N/A'}%</strong>
                  </div>
                  <p className="text-[10px] text-[var(--ink-tertiary)] mt-1">
                    Risk Multiplier = Claim Probability &divide; Neutral Probability ({step3Quote.claim_prob_pct}% &divide; {step3Quote.neutral_baseline_claim_prob_pct}% = {formatRatio(step3Quote.relative_risk_multiplier ?? step3Quote.relative_hazard_multiplier)}).
                  </p>
                </div>
              </div>

              {/* Mandatory Clarification Notice beside Risk Figure */}
              <div className="p-3 bg-[var(--bg-subtle)] border-l-3 border-[var(--border-strong)] text-[12px] text-[var(--ink-secondary)]">
                <strong>Area-Level Metric Disclosure:</strong> The trigger probability above represents{' '}
                <span className="font-semibold text-[var(--ink-primary)]">
                  area-level risk for this district and crop, not a personal prediction
                </span>{' '}
                for any individual farm holding.
              </div>

              {/* Substituted Numerical Formula Box */}
              <div className="bg-[var(--bg-subtle)] p-4 border border-[var(--border-ledger)] space-y-3">
                <h3 className="text-[12px] font-semibold uppercase tracking-wider text-[var(--ink-tertiary)]">
                  Actuarial Rating Derivation &amp; Substituted Values
                </h3>
                <div className="space-y-2 font-mono text-[12px] text-[var(--ink-primary)] bg-white p-3 border border-[var(--border-ledger)]">
                  <div>
                    <span className="text-[var(--ink-tertiary)]">1. Total Sum Insured:</span>{' '}
                    <span>{step3Quote.area_acres} acres &times; ₹{step3Quote.sum_insured_per_acre_inr.toLocaleString('en-IN')} = </span>
                    <strong className="font-bold">{formatCurrencyPaisa(step3Quote.total_sum_insured_inr)}</strong>
                  </div>
                  <div>
                    <span className="text-[var(--ink-tertiary)]">2. Expected Loss:</span>{' '}
                    <span>{step3Quote.claim_prob_pct}% (P) &times; {formatCurrencyPaisa(step3Quote.total_sum_insured_inr)} (SI) &times; {(step3Quote.loss_severity != null ? step3Quote.loss_severity * 100 : meta.assumptions.loss_severity_pct).toFixed(1)}% (Severity [Assumption]) = </span>
                    <strong className="font-bold">{formatCurrencyPaisa(step3Quote.expected_loss_inr)}</strong>
                  </div>
                  <div>
                    <span className="text-[var(--ink-tertiary)]">3. Gross Premium:</span>{' '}
                    <span>{formatCurrencyPaisa(step3Quote.expected_loss_inr)} (EL) &times; (1 + {(step3Quote.loading_factor ?? meta.assumptions.loading_pct / 100).toFixed(2)} [Loading Assumption]) = </span>
                    <strong className="font-bold text-[var(--accent-ochre-dark)]">{formatCurrencyPaisa(step3Quote.gross_premium_inr)}</strong>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-[11px] text-[var(--ink-secondary)] pt-1">
                  <div>
                    <span className="font-semibold uppercase text-[var(--ink-primary)]">Loss Severity: {(step3Quote.loss_severity != null ? step3Quote.loss_severity * 100 : meta.assumptions.loss_severity_pct).toFixed(1)}%</span>{' '}
                    <span className="font-mono px-1 py-0.2 bg-stone-200 text-stone-800 rounded-xs">[Assumption]</span>
                    <p className="mt-0.5">Assumed average loss on a claim trigger. Not based on payout data.</p>
                  </div>
                  <div>
                    <span className="font-semibold uppercase text-[var(--ink-primary)]">Commercial Loading: {(step3Quote.loading_factor != null ? step3Quote.loading_factor * 100 : meta.assumptions.loading_pct).toFixed(1)}%</span>{' '}
                    <span className="font-mono px-1 py-0.2 bg-stone-200 text-stone-800 rounded-xs">[Assumption]</span>
                    <p className="mt-0.5">Actuarial expense allowance covering capital reserving and administrative costs.</p>
                  </div>
                </div>
              </div>

              {/* High-Risk Non-Refusal & Advisory Banner */}
              {isHighTier && (
                <div className="p-4 bg-red-50/70 border border-[var(--hazard-critical)] text-[12px] text-[var(--hazard-critical)] space-y-2">
                  <div className="flex items-center gap-2">
                    <span className="text-[16px]" aria-hidden="true">⚠️</span>
                    <strong className="text-[14px] uppercase font-serif tracking-tight">
                      High Risk Tier &mdash; Full Cover Available
                    </strong>
                  </div>
                  <p className="leading-relaxed">
                    <strong>Design rule:</strong> Under AgriRisk AI's prediction-first charter, cover is never refused.
                    Because prevailing climate indicators show elevated crop-failure risk ({step3Quote.claim_prob_pct}% probability, {formatRatio(step3Quote.relative_risk_multiplier ?? step3Quote.relative_hazard_multiplier)} risk multiplier),
                    an agronomic advisory is attached to support proactive drought mitigation.
                  </p>
                  {advisoryData && (
                    <div className="p-2.5 bg-white border border-red-200 text-[11px] text-[var(--ink-primary)] space-y-1.5">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold uppercase text-[var(--hazard-critical)]">Attached Agronomic Advisory ({step3Quote.crop}, {step3Quote.season}):</span>
                        <Link
                          to={`/advisory/${step3Quote.district}/${step3Quote.crop}`}
                          className="font-medium underline text-[var(--ink-primary)] hover:text-black flex items-center gap-1"
                        >
                          <span>Full Advisory &rarr;</span>
                        </Link>
                      </div>
                      <ul className="space-y-1.5 text-[var(--ink-secondary)]">
                        {(advisoryData.recommendation_details || advisoryData.agronomic_recommendations.map(r => ({ text: r, source: 'source needed' }))).slice(0, 3).map((item, i) => (
                          <li key={i} className="flex flex-col sm:flex-row sm:items-baseline justify-between gap-1 border-b border-stone-100 pb-1 last:border-0">
                            <span>&bull; {item.text}</span>
                            <span className="shrink-0 text-[10px] font-mono px-1 py-0.5 rounded-xs">
                              {item.source === 'source needed' ? (
                                <span className="text-amber-800 bg-amber-50 border border-amber-300 px-1 py-0.5 rounded-xs font-semibold">source needed</span>
                              ) : (
                                <span className="text-[var(--ink-tertiary)] bg-stone-100 border border-stone-200 px-1 py-0.5 rounded-xs">Source: {item.source}</span>
                              )}
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              )}

              {/* Gemini /chat Explain This Quote Action */}
              <div className="pt-2 border-t border-[var(--border-ledger)]">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <button
                    type="button"
                    onClick={handleExplainQuote}
                    disabled={chatMutation.isPending}
                    className="py-2 px-4 bg-[var(--bg-subtle)] hover:bg-stone-200 text-[var(--ink-primary)] border border-[var(--border-ledger)] font-medium text-[12px] flex items-center gap-2 transition-colors disabled:opacity-50"
                  >
                    <span>💡</span>
                    <span>{chatMutation.isPending ? 'Generating Explanation...' : 'Explain This Quote (Plain Language)'}</span>
                  </button>

                  <span className="text-[11px] font-mono text-[var(--ink-tertiary)]">
                    Model: v{step3Quote.model_version} (Cox Survival at Horizon)
                  </span>
                </div>

                {chatMutation.isError && (
                  <p className="text-[11px] text-[var(--hazard-critical)] mt-2 font-medium">
                    {chatMutation.error?.message || 'Explanation currently unavailable.'}
                  </p>
                )}

                {displayChatResponse && (
                  <div className="mt-3 p-4 bg-white border border-[var(--border-ledger)] text-[13px] text-[var(--ink-primary)] space-y-2">
                    <div className="flex items-center justify-between border-b border-[var(--border-ledger)] pb-2 text-[11px] text-[var(--ink-tertiary)]">
                      <span className="font-semibold uppercase">Explanation ({displayChatResponse.explanation_source})</span>
                      <span className="font-mono">Grounding verified</span>
                    </div>
                    <p className="leading-relaxed whitespace-pre-line text-[var(--ink-secondary)]">{displayChatResponse.reply}</p>
                    <p className="text-[10px] text-[var(--ink-tertiary)] italic pt-1 border-t border-stone-100">
                      {displayChatResponse.disclaimer}
                    </p>
                  </div>
                )}
              </div>

              {/* Step Navigation Controls */}
              <div className="pt-4 border-t border-[var(--border-ledger)] flex items-center justify-between">
                <button
                  type="button"
                  onClick={() => setCurrentStep(2)}
                  className="py-2 px-4 border border-[var(--border-ledger)] bg-white text-[var(--ink-secondary)] hover:text-[var(--ink-primary)] text-[13px] font-medium"
                >
                  &larr; Back to Holding Details
                </button>

                <button
                  type="button"
                  onClick={() => setCurrentStep(4)}
                  className="py-2.5 px-6 bg-[var(--ink-primary)] text-white hover:bg-stone-800 text-[13px] font-medium rounded-xs flex items-center gap-2"
                >
                  <span>Proceed to Choose Schemes</span>
                  <span>&rarr;</span>
                </button>
              </div>
            </div>
          </div>
          );
        })()}

        {/* =========================================================================
            STEP 4: CHOOSE SCHEMES
            ========================================================================= */}
        {currentStep === 4 && activeQuote && (
          <div className="max-w-4xl mx-auto space-y-6">
            <div className="bg-[var(--bg-surface)] p-6 border border-[var(--border-ledger)] space-y-6">
                {/* Step Header */}
                {activeQuote.is_backtest && (
                  <div className="p-3 bg-amber-50 border border-amber-300 text-amber-900 rounded-xs flex items-center justify-between text-[13px] font-medium">
                    <div className="flex items-center gap-2">
                      <span className="font-mono" aria-hidden="true">⚠️</span>
                      <span><strong>{activeQuote.backtest_label || 'Backtest, not issuable'}</strong> &mdash; Historical backtest quotes cannot be bound into policies.</span>
                    </div>
                    <span className="text-[11px] font-mono uppercase px-2 py-0.5 bg-amber-200/60 rounded-xs">
                      Issuance Blocked
                    </span>
                  </div>
                )}
                <div className="pb-4 border-b border-[var(--border-ledger)]">
                  <h2 className="font-serif font-semibold text-[18px] text-[var(--ink-primary)]">
                    Step 4: Select Co-Financing Schemes
                  </h2>
                <p className="text-[13px] text-[var(--ink-secondary)] mt-0.5">
                  Gross Commercial Premium: <strong className="font-mono font-semibold text-[var(--ink-primary)]">{formatCurrencyPaisa(activeQuote.gross_premium_inr)}</strong> &mdash; Select up to one government and one private/sponsor scheme to co-finance premium.
                </p>
              </div>

              {/* Actuarial & Co-Financing Architecture Note */}
              <div className="p-3 bg-stone-50 border border-[var(--border-ledger)] text-[12px] text-[var(--ink-secondary)] space-y-1 rounded-xs">
                <div className="flex items-center gap-1.5 text-[var(--ink-primary)] font-medium">
                  <span>Co-Financing Architecture &amp; Actuarial Assumptions</span>
                </div>
                <p>
                  <strong>Actuarial Assumption:</strong> The {meta.model_family} model premium is treated as the actuarial premium under official guideline rules.
                  {schemesCatalog?.pmfby_parameters ? (
                    <>
                      {' '}Farmer guideline payable under PMFBY is {(schemesCatalog.pmfby_parameters.farmer_rates?.kharif_foodgrains_oilseeds * 100).toFixed(1)}% of Sum Insured for Kharif foodgrains/oilseeds ({(schemesCatalog.pmfby_parameters.farmer_rates?.rabi_foodgrains_oilseeds * 100).toFixed(1)}% Rabi, {(schemesCatalog.pmfby_parameters.farmer_rates?.commercial_horticultural * 100).toFixed(1)}% commercial). Centre premium rate subsidy is capped at {(schemesCatalog.pmfby_parameters.unirrigated_premium_rate_cap * 100).toFixed(0)}% for un-irrigated ({(schemesCatalog.pmfby_parameters.irrigated_premium_rate_cap * 100).toFixed(0)}% for irrigated) holdings; the State absorbs any excess subsidy above the cap.
                    </>
                  ) : null}
                </p>
                <p>
                  <strong>Private Scheme Offset:</strong> Private/sponsor co-financing offsets the farmer guideline share down to ₹0.00 while Centre and State shares remain untouched.
                </p>
              </div>

              {/* Catalog Error Alert Card */}
              {isSchemesError && (
                <div role="alert" className="p-4 bg-red-50 border border-red-300 rounded-xs space-y-2">
                  <div className="font-semibold text-[13px] text-red-900">
                    Unable to load co-financing schemes
                  </div>
                  <p className="text-[12px] text-red-700">
                    Failed to load schemes catalog: {schemesError instanceof Error ? schemesError.message : 'Network error'}. Please check the server connection and retry.
                  </p>
                  <button
                    type="button"
                    onClick={() => refetchSchemes()}
                    className="px-3 py-1 bg-red-800 text-white text-[12px] font-medium rounded-xs hover:bg-red-900"
                  >
                    Retry
                  </button>
                </div>
              )}

              {/* Scheme Selection Columns (Side-by-Side on Desktop, Stacked on Mobile) */}
              {!isSchemesError && (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-6 items-start">
                  {/* Column 1: Government Schemes */}
                  <div className="space-y-3 bg-[var(--bg-subtle)] p-4 border border-[var(--border-ledger)]">
                    <div className="flex items-center justify-between border-b border-[var(--border-ledger)] pb-2">
                      <h3 className="font-serif font-semibold text-[14px] text-[var(--ink-primary)]">
                        Government Schemes
                      </h3>
                      <span className="text-[11px] font-mono text-[var(--ink-tertiary)]">
                        {isSchemesLoading
                          ? 'Loading schemes...'
                          : `${govSelectableCount} selectable, ${govVerifiedCount} being verified`}
                      </span>
                    </div>

                    {isSchemesLoading ? (
                      <div className="space-y-2.5 animate-pulse p-1" aria-label="Loading government schemes">
                        <div className="h-12 bg-stone-200 rounded-xs"></div>
                        <div className="h-16 bg-stone-200 rounded-xs"></div>
                        <div className="h-16 bg-stone-200 rounded-xs"></div>
                        <div className="h-16 bg-stone-200 rounded-xs"></div>
                      </div>
                    ) : (
                      <fieldset className="space-y-2" aria-label="Select government co-financing scheme">
                        {/* None Option */}
                        <label
                          className={`flex items-start gap-3 p-3 border rounded-xs cursor-pointer transition-colors ${
                            selectedGovSchemeId === null
                              ? 'bg-white border-[var(--ink-primary)] shadow-xs'
                              : 'bg-white/80 border-[var(--border-ledger)] hover:bg-white'
                          }`}
                        >
                          <input
                            type="radio"
                            name="gov_scheme"
                            value=""
                            checked={selectedGovSchemeId === null}
                            onChange={() => setSelectedGovSchemeId(null)}
                            className="mt-1"
                          />
                          <div className="text-[13px]">
                            <div className="font-semibold text-[var(--ink-primary)]">None</div>
                            <div className="text-[11px] text-[var(--ink-tertiary)]">No government scheme co-financing selected</div>
                          </div>
                        </label>

                        {/* Official Rules (Tier 1) */}
                        {govOfficial.length > 0 && (
                          <div className="space-y-2 pt-2 border-t border-[var(--border-ledger)]">
                            <div className="text-[10px] font-mono font-bold uppercase tracking-wider text-[var(--ink-tertiary)]">
                              Official rules
                            </div>
                            {govOfficial.map((s) => {
                              const isDisabled = !!s.disabled;
                              const isSelected = selectedGovSchemeId === s.id;
                              return (
                                <label
                                  key={s.id}
                                  className={`flex items-start gap-3 p-3 border rounded-xs transition-colors ${
                                    isDisabled
                                      ? 'bg-stone-50/70 border-stone-200 opacity-60 cursor-not-allowed'
                                      : isSelected
                                      ? 'bg-amber-50/50 border-[var(--ink-primary)] shadow-xs cursor-pointer'
                                      : 'bg-white border-[var(--border-ledger)] hover:bg-stone-50 cursor-pointer'
                                  }`}
                                >
                                  <input
                                    type="radio"
                                    name="gov_scheme"
                                    value={s.id}
                                    disabled={isDisabled}
                                    checked={isSelected}
                                    onChange={() => !isDisabled && setSelectedGovSchemeId(s.id)}
                                    className="mt-1"
                                  />
                                  <div className="text-[12px] space-y-1 w-full">
                                    <div className="flex items-center justify-between gap-2 flex-wrap">
                                      <span className="font-semibold text-[13px] text-[var(--ink-primary)]">{s.name}</span>
                                      <div className="flex items-center gap-1.5">
                                        <span className="text-[10px] font-mono uppercase px-1.5 py-0.2 bg-blue-100 text-blue-800 border border-blue-300 rounded-xs">
                                          Official Rule
                                        </span>
                                        {isDisabled ? (
                                          <span
                                            className="text-[10px] font-mono uppercase px-1.5 py-0.2 bg-amber-100 text-amber-900 border border-amber-300 rounded-xs"
                                            title={s.note || 'Operational parameters being verified'}
                                          >
                                            Details being verified
                                          </span>
                                        ) : (
                                          <span className="text-[12px] font-mono font-bold text-stone-900 bg-stone-100 px-1.5 py-0.2 rounded-xs">
                                            PMFBY Guideline
                                          </span>
                                        )}
                                      </div>
                                    </div>
                                    <p className="text-[11px] text-[var(--ink-secondary)] leading-relaxed">{s.description}</p>
                                    {s.note && (
                                      <p className="text-[10px] text-[var(--ink-tertiary)] italic">{s.note}</p>
                                    )}
                                  </div>
                                </label>
                              );
                            })}
                          </div>
                        )}

                        {/* Linked Programmes (Modelled Share) */}
                        {govLinked.length > 0 && (
                          <div className="space-y-2 pt-2 border-t border-[var(--border-ledger)]">
                            <div className="text-[10px] font-mono font-bold uppercase tracking-wider text-[var(--ink-tertiary)]">
                              Linked programmes (modelled share)
                            </div>
                            <div className="p-2.5 bg-stone-50 border border-stone-200 text-stone-700 text-[11px] rounded-xs mb-2 leading-relaxed">
                              These are real programmes. They do not pay a fixed share of crop-insurance premium. The percentages are assumptions made for this demonstration, and no participation or endorsement by any named organisation is implied.
                            </div>
                            {govLinked.map((s) => (
                              <label
                                key={s.id}
                                className={`flex items-start gap-3 p-3 border rounded-xs cursor-pointer transition-colors ${
                                  selectedGovSchemeId === s.id
                                    ? 'bg-amber-50/50 border-[var(--ink-primary)] shadow-xs'
                                    : 'bg-white border-[var(--border-ledger)] hover:bg-stone-50'
                                }`}
                              >
                                <input
                                  type="radio"
                                  name="gov_scheme"
                                  value={s.id}
                                  checked={selectedGovSchemeId === s.id}
                                  onChange={() => setSelectedGovSchemeId(s.id)}
                                  className="mt-1"
                                />
                                <div className="text-[12px] space-y-1 w-full">
                                  <div className="flex items-center justify-between gap-2 flex-wrap">
                                    <span className="font-semibold text-[13px] text-[var(--ink-primary)]">{s.name}</span>
                                    <div className="flex items-center gap-1.5 flex-wrap">
                                      <span className="text-[10px] font-mono uppercase px-1.5 py-0.2 bg-stone-100 text-stone-700 border border-stone-300 rounded-xs">
                                        Real programme, share is an assumption
                                      </span>
                                      <span className="text-[12px] font-mono font-bold text-stone-900 bg-stone-100 px-1.5 py-0.2 rounded-xs">
                                        {s.share_percent}%
                                      </span>
                                    </div>
                                  </div>
                                  {s.note && (
                                    <p className="text-[10px] text-[var(--ink-tertiary)] italic">{s.note}</p>
                                  )}
                                  {s.real_world_role && (
                                    <details className="mt-1 text-[11px]">
                                      <summary className="cursor-pointer text-stone-600 hover:text-stone-900 font-medium select-none">
                                        What this is
                                      </summary>
                                      <p className="mt-1 text-stone-600 pl-2 border-l border-stone-300 italic">
                                        {s.real_world_role}
                                      </p>
                                    </details>
                                  )}
                                </div>
                              </label>
                            ))}
                          </div>
                        )}

                        {/* Custom User-Added Schemes */}
                        {govCustom.length > 0 && (
                          <div className="space-y-2 pt-2 border-t border-[var(--border-ledger)]">
                            {govCustom.map((s) => (
                              <label
                                key={s.id}
                                className={`flex items-start gap-3 p-3 border rounded-xs cursor-pointer transition-colors ${
                                  selectedGovSchemeId === s.id
                                    ? 'bg-amber-50/50 border-[var(--ink-primary)] shadow-xs'
                                    : 'bg-white border-[var(--border-ledger)] hover:bg-stone-50'
                                }`}
                              >
                                <input
                                  type="radio"
                                  name="gov_scheme"
                                  value={s.id}
                                  checked={selectedGovSchemeId === s.id}
                                  onChange={() => setSelectedGovSchemeId(s.id)}
                                  className="mt-1"
                                />
                                <div className="text-[12px] space-y-1 w-full">
                                  <div className="flex items-center justify-between gap-2 flex-wrap">
                                    <span className="font-semibold text-[13px] text-[var(--ink-primary)]">{s.name}</span>
                                    <div className="flex items-center gap-1.5">
                                      <span className="text-[10px] font-mono uppercase px-1.5 py-0.2 bg-amber-100 text-amber-900 border border-amber-300 rounded-xs">
                                        User-added, unverified
                                      </span>
                                      <span className="text-[12px] font-mono font-bold text-stone-900 bg-stone-100 px-1.5 py-0.2 rounded-xs">
                                        {s.share_percent}%
                                      </span>
                                      <button
                                        type="button"
                                        onClick={(e) => {
                                          e.stopPropagation();
                                          handleDeleteScheme(s.id, 'government');
                                        }}
                                        title="Delete custom scheme"
                                        className="text-[12px] text-stone-500 hover:text-red-700 px-1 font-bold leading-none"
                                      >
                                        &times;
                                      </button>
                                    </div>
                                  </div>
                                  {s.description && (
                                    <p className="text-[11px] text-[var(--ink-secondary)] leading-relaxed">{s.description}</p>
                                  )}
                                </div>
                              </label>
                            ))}
                          </div>
                        )}
                      </fieldset>
                    )}

                    {/* Add Custom Government Scheme Form / Toggle */}
                    <div className="pt-2 border-t border-[var(--border-ledger)]">
                      {!isAddingGovScheme ? (
                        <button
                          type="button"
                          onClick={() => setIsAddingGovScheme(true)}
                          className="w-full py-1.5 px-3 bg-white hover:bg-stone-50 text-[var(--ink-primary)] border border-[var(--border-ledger)] text-[12px] font-medium rounded-xs flex items-center justify-center gap-1 transition-colors"
                        >
                          <span>+ Add a scheme</span>
                        </button>
                      ) : (
                        <form onSubmit={handleCreateGovScheme} className="p-3 bg-white border border-[var(--border-ledger)] space-y-2.5 rounded-xs">
                          <div className="font-semibold text-[12px] text-[var(--ink-primary)] border-b border-[var(--border-ledger)] pb-1">
                            Add Custom Government Scheme
                          </div>
                          <div>
                            <label className="block text-[11px] font-medium text-[var(--ink-secondary)] mb-0.5">Scheme Name *</label>
                            <input
                              type="text"
                              required
                              minLength={meta.validation.custom_scheme_name_len.min}
                              maxLength={meta.validation.custom_scheme_name_len.max}
                              value={govFormName}
                              onChange={(e) => setGovFormName(e.target.value)}
                              placeholder="e.g. Custom Government Subsidy"
                              className="w-full text-[12px] p-1.5 border border-[var(--border-ledger)] rounded-xs"
                            />
                          </div>
                          <div>
                            <label className="block text-[11px] font-medium text-[var(--ink-secondary)] mb-0.5">Share of Premium (%) *</label>
                            <input
                              type="number"
                              required
                              step="0.1"
                              min={meta.validation.custom_scheme_share_pct.min}
                              max={meta.validation.custom_scheme_share_pct.max}
                              value={govFormShare}
                              onChange={(e) => setGovFormShare(e.target.value)}
                              placeholder="Enter share %"
                              className="w-full text-[12px] p-1.5 border border-[var(--border-ledger)] rounded-xs"
                            />
                          </div>
                          <div>
                            <label className="block text-[11px] font-medium text-[var(--ink-secondary)] mb-0.5">Description (optional)</label>
                            <input
                              type="text"
                              maxLength={140}
                              value={govFormDesc}
                              onChange={(e) => setGovFormDesc(e.target.value)}
                              placeholder="Brief description (max 140 chars)"
                              className="w-full text-[12px] p-1.5 border border-[var(--border-ledger)] rounded-xs"
                            />
                          </div>
                          {govFormError && (
                            <p className="text-[11px] text-[var(--hazard-critical)] font-medium">{govFormError}</p>
                          )}
                          <div className="flex items-center gap-2 pt-1">
                            <button
                              type="submit"
                              disabled={isSubmittingGov}
                              className="px-3 py-1 bg-[var(--ink-primary)] text-white text-[12px] font-medium rounded-xs hover:bg-stone-800 disabled:opacity-50"
                            >
                              {isSubmittingGov ? 'Saving...' : 'Save & Select'}
                            </button>
                            <button
                              type="button"
                              onClick={() => { setIsAddingGovScheme(false); setGovFormError(null); }}
                              className="px-3 py-1 bg-stone-100 text-[var(--ink-secondary)] text-[12px] hover:text-[var(--ink-primary)] rounded-xs"
                            >
                              Cancel
                            </button>
                          </div>
                        </form>
                      )}
                    </div>
                  </div>

                  {/* Column 2: Private and Sponsor Schemes */}
                  <div className="space-y-3 bg-[var(--bg-subtle)] p-4 border border-[var(--border-ledger)]">
                    <div className="flex items-center justify-between border-b border-[var(--border-ledger)] pb-2">
                      <h3 className="font-serif font-semibold text-[14px] text-[var(--ink-primary)]">
                        Private &amp; Sponsor Schemes
                      </h3>
                      <span className="text-[11px] font-mono text-[var(--ink-tertiary)]">
                        {isSchemesLoading
                          ? 'Loading schemes...'
                          : `${privSelectableCount} selectable, ${privVerifiedCount} being verified`}
                      </span>
                    </div>

                  <fieldset className="space-y-2" aria-label="Select private or sponsor co-financing scheme">
                    {/* None Option */}
                    <label
                      className={`flex items-start gap-3 p-3 border rounded-xs cursor-pointer transition-colors ${
                        selectedPrivateSchemeId === null
                          ? 'bg-white border-[var(--ink-primary)] shadow-xs'
                          : 'bg-white/80 border-[var(--border-ledger)] hover:bg-white'
                      }`}
                    >
                      <input
                        type="radio"
                        name="priv_scheme"
                        value=""
                        checked={selectedPrivateSchemeId === null}
                        onChange={() => setSelectedPrivateSchemeId(null)}
                        className="mt-1"
                      />
                      <div className="text-[13px]">
                        <div className="font-semibold text-[var(--ink-primary)]">None</div>
                        <div className="text-[11px] text-[var(--ink-tertiary)]">No private or corporate sponsor co-financing selected</div>
                      </div>
                    </label>

                    {/* Empty State if No Schemes */}
                    {schemesCatalog && schemesCatalog.private.length === 0 && (
                      <div className="p-3 bg-white border border-dashed border-[var(--border-ledger)] text-center space-y-2 rounded-xs">
                        <p className="text-[12px] text-[var(--ink-secondary)]">
                          No eligible scheme for {district}, {crop}, {season}.
                        </p>
                      </div>
                    )}

                    {/* Official Rules (Group 1) */}
                    {privOfficial.length > 0 && (
                      <div className="space-y-2 pt-2 border-t border-[var(--border-ledger)]">
                        <div className="text-[10px] font-mono font-bold uppercase tracking-wider text-[var(--ink-tertiary)]">
                          Official rules
                        </div>
                        {privOfficial.map((s) => (
                          <label
                            key={s.id}
                            className={`flex items-start gap-3 p-3 border rounded-xs cursor-pointer transition-colors ${
                              selectedPrivateSchemeId === s.id
                                ? 'bg-amber-50/50 border-[var(--ink-primary)] shadow-xs'
                                : 'bg-white border-[var(--border-ledger)] hover:bg-stone-50'
                            }`}
                          >
                            <input
                              type="radio"
                              name="priv_scheme"
                              value={s.id}
                              checked={selectedPrivateSchemeId === s.id}
                              onChange={() => setSelectedPrivateSchemeId(s.id)}
                              className="mt-1"
                            />
                            <div className="text-[12px] space-y-1 w-full">
                              <div className="flex items-center justify-between gap-2 flex-wrap">
                                <span className="font-semibold text-[13px] text-[var(--ink-primary)]">{s.name}</span>
                                <span className="text-[10px] font-mono uppercase px-1.5 py-0.2 bg-blue-100 text-blue-800 border border-blue-300 rounded-xs">
                                  Official Rule
                                </span>
                              </div>
                              <p className="text-[11px] text-[var(--ink-secondary)] leading-relaxed">{s.description}</p>
                            </div>
                          </label>
                        ))}
                      </div>
                    )}

                    {/* Linked Programmes (Modelled Share) (Group 2) */}
                    {privLinked.length > 0 && (
                      <div className="space-y-2 pt-2 border-t border-[var(--border-ledger)]">
                        <div className="text-[10px] font-mono font-bold uppercase tracking-wider text-[var(--ink-tertiary)]">
                          Linked programmes (modelled share)
                        </div>
                        <div className="p-2.5 bg-stone-50 border border-stone-200 text-stone-700 text-[11px] rounded-xs mb-2 leading-relaxed">
                          These are real programmes. They do not pay a fixed share of crop-insurance premium. The percentages are assumptions made for this demonstration, and no participation or endorsement by any named organisation is implied.
                        </div>
                        {privLinked.map((s) => (
                          <label
                            key={s.id}
                            className={`flex items-start gap-3 p-3 border rounded-xs cursor-pointer transition-colors ${
                              selectedPrivateSchemeId === s.id
                                ? 'bg-amber-50/50 border-[var(--ink-primary)] shadow-xs'
                                : 'bg-white border-[var(--border-ledger)] hover:bg-stone-50'
                            }`}
                          >
                            <input
                              type="radio"
                              name="priv_scheme"
                              value={s.id}
                              checked={selectedPrivateSchemeId === s.id}
                              onChange={() => setSelectedPrivateSchemeId(s.id)}
                              className="mt-1"
                            />
                            <div className="text-[12px] space-y-1 w-full">
                              <div className="flex items-center justify-between gap-2 flex-wrap">
                                <span className="font-semibold text-[13px] text-[var(--ink-primary)]">{s.name}</span>
                                <div className="flex items-center gap-1.5 flex-wrap">
                                  <span className="text-[10px] font-mono uppercase px-1.5 py-0.2 bg-stone-100 text-stone-700 border border-stone-300 rounded-xs">
                                    Real programme, share is an assumption
                                  </span>
                                  <span className="text-[12px] font-mono font-bold text-amber-900 bg-amber-100/70 px-1.5 py-0.2 rounded-xs">
                                    {s.share_percent}%
                                  </span>
                                </div>
                              </div>
                              {s.note && (
                                <p className="text-[10px] text-[var(--ink-tertiary)] italic">{s.note}</p>
                              )}
                              {s.real_world_role && (
                                <details className="mt-1 text-[11px]">
                                  <summary className="cursor-pointer text-stone-600 hover:text-stone-900 font-medium select-none">
                                    What this is
                                  </summary>
                                  <p className="mt-1 text-stone-600 pl-2 border-l border-stone-300 italic">
                                    {s.real_world_role}
                                  </p>
                                </details>
                              )}
                            </div>
                          </label>
                        ))}
                      </div>
                    )}

                    {/* Custom User-Added Schemes */}
                    {privCustom.length > 0 && (
                      <div className="space-y-2 pt-2 border-t border-[var(--border-ledger)]">
                        {privCustom.map((s) => (
                          <label
                            key={s.id}
                            className={`flex items-start gap-3 p-3 border rounded-xs cursor-pointer transition-colors ${
                              selectedPrivateSchemeId === s.id
                                ? 'bg-amber-50/50 border-[var(--ink-primary)] shadow-xs'
                                : 'bg-white border-[var(--border-ledger)] hover:bg-stone-50'
                            }`}
                          >
                            <input
                              type="radio"
                              name="priv_scheme"
                              value={s.id}
                              checked={selectedPrivateSchemeId === s.id}
                              onChange={() => setSelectedPrivateSchemeId(s.id)}
                              className="mt-1"
                            />
                            <div className="text-[12px] space-y-1 w-full">
                              <div className="flex items-center justify-between gap-2 flex-wrap">
                                <span className="font-semibold text-[13px] text-[var(--ink-primary)]">{s.name}</span>
                                <div className="flex items-center gap-1.5">
                                  <span className="text-[10px] font-mono uppercase px-1.5 py-0.2 bg-amber-100 text-amber-900 border border-amber-300 rounded-xs">
                                    User-added, unverified
                                  </span>
                                  <span className="text-[12px] font-mono font-bold text-amber-900 bg-amber-100/70 px-1.5 py-0.2 rounded-xs">
                                    {s.share_percent}%
                                  </span>
                                  <button
                                    type="button"
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      handleDeleteScheme(s.id, 'private');
                                    }}
                                    title="Delete custom scheme"
                                    className="text-[12px] text-stone-500 hover:text-red-700 px-1 font-bold leading-none"
                                  >
                                    &times;
                                  </button>
                                </div>
                              </div>
                              {s.description && (
                                <p className="text-[11px] text-[var(--ink-secondary)] leading-relaxed">{s.description}</p>
                              )}
                            </div>
                          </label>
                        ))}
                      </div>
                    )}
                  </fieldset>

                  {/* Add Custom Private Scheme Form / Toggle */}
                  <div className="pt-2 border-t border-[var(--border-ledger)]">
                    {!isAddingPrivScheme ? (
                      <button
                        type="button"
                        onClick={() => setIsAddingPrivScheme(true)}
                        className="w-full py-1.5 px-3 bg-white hover:bg-stone-50 text-[var(--ink-primary)] border border-[var(--border-ledger)] text-[12px] font-medium rounded-xs flex items-center justify-center gap-1 transition-colors"
                      >
                        <span>+ Add a scheme</span>
                      </button>
                    ) : (
                      <form onSubmit={handleCreatePrivScheme} className="p-3 bg-white border border-[var(--border-ledger)] space-y-2.5 rounded-xs">
                        <div className="font-semibold text-[12px] text-[var(--ink-primary)] border-b border-[var(--border-ledger)] pb-1">
                          Add Custom Private / Sponsor Scheme
                        </div>
                        <div>
                          <label className="block text-[11px] font-medium text-[var(--ink-secondary)] mb-0.5">Scheme Name *</label>
                          <input
                            type="text"
                            required
                            minLength={meta.validation.custom_scheme_name_len.min}
                            maxLength={meta.validation.custom_scheme_name_len.max}
                            value={privFormName}
                            onChange={(e) => setPrivFormName(e.target.value)}
                            placeholder="e.g. Custom Sponsor Contribution"
                            className="w-full text-[12px] p-1.5 border border-[var(--border-ledger)] rounded-xs"
                          />
                        </div>
                        <div>
                          <label className="block text-[11px] font-medium text-[var(--ink-secondary)] mb-0.5">Share of Premium (%) *</label>
                          <input
                            type="number"
                            required
                            step="0.1"
                            min={meta.validation.custom_scheme_share_pct.min}
                            max={meta.validation.custom_scheme_share_pct.max}
                            value={privFormShare}
                            onChange={(e) => setPrivFormShare(e.target.value)}
                            placeholder="Enter share %"
                            className="w-full text-[12px] p-1.5 border border-[var(--border-ledger)] rounded-xs"
                          />
                        </div>
                        <div>
                          <label className="block text-[11px] font-medium text-[var(--ink-secondary)] mb-0.5">Description (optional)</label>
                          <input
                            type="text"
                            maxLength={140}
                            value={privFormDesc}
                            onChange={(e) => setPrivFormDesc(e.target.value)}
                            placeholder="Brief description (max 140 chars)"
                            className="w-full text-[12px] p-1.5 border border-[var(--border-ledger)] rounded-xs"
                          />
                        </div>
                        {privFormError && (
                          <p className="text-[11px] text-[var(--hazard-critical)] font-medium">{privFormError}</p>
                        )}
                        <div className="flex items-center gap-2 pt-1">
                          <button
                            type="submit"
                            disabled={isSubmittingPriv}
                            className="px-3 py-1 bg-[var(--ink-primary)] text-white text-[12px] font-medium rounded-xs hover:bg-stone-800 disabled:opacity-50"
                          >
                            {isSubmittingPriv ? 'Saving...' : 'Save & Select'}
                          </button>
                          <button
                            type="button"
                            onClick={() => { setIsAddingPrivScheme(false); setPrivFormError(null); }}
                            className="px-3 py-1 bg-stone-100 text-[var(--ink-secondary)] text-[12px] hover:text-[var(--ink-primary)] rounded-xs"
                          >
                            Cancel
                          </button>
                        </div>
                      </form>
                    )}
                  </div>
                </div>
              </div>
              )}

              {/* Related Programmes Panel (Reference Only) */}
              {schemesCatalog?.reference_only && schemesCatalog.reference_only.length > 0 && (
                <details className="mt-4 border border-[var(--border-ledger)] bg-[var(--bg-subtle)] p-3 rounded-xs text-[12px]">
                  <summary className="cursor-pointer font-semibold text-[var(--ink-primary)] select-none">
                    Related programmes ({schemesCatalog.reference_only.length}) &mdash; Reference only (not premium co-funders)
                  </summary>
                  <div className="mt-3 space-y-2 pt-2 border-t border-[var(--border-ledger)]">
                    {schemesCatalog.reference_only.map((r) => (
                      <div key={r.id} className="p-2.5 bg-white border border-[var(--border-ledger)] rounded-xs flex flex-col gap-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-[13px] text-[var(--ink-primary)]">{r.name}</span>
                          <span className="text-[10px] font-mono uppercase px-1.5 py-0.2 bg-stone-100 text-stone-600 border border-stone-200 rounded-xs">
                            Reference Only
                          </span>
                        </div>
                        <p className="text-[11px] text-[var(--ink-secondary)]">{r.note}</p>
                        <div className="text-[10px] text-[var(--ink-tertiary)] font-mono">Source: {r.source}</div>
                      </div>
                    ))}
                  </div>
                </details>
              )}

              {/* Server-Side Live Funding Summary & Adjustment Alert (Part 2 Field-Ledger Redesign) */}
              {(() => {
                const totalPrem = fundingQuote ? fundingQuote.premium_paise / 100 : (activeFunding?.total_premium_inr ?? activeQuote.gross_premium_inr);
                const govPct = fundingQuote ? fundingQuote.government.percent : (activeFunding?.govt_pct ?? 0.0);
                const govPaise = fundingQuote ? fundingQuote.government.paise : Math.round((activeFunding?.govt_inr ?? 0.0) * 100);
                const govInr = govPaise / 100;

                const privPct = fundingQuote ? fundingQuote.private.percent : (activeFunding?.csr_pct ?? 0.0);
                const privPaise = fundingQuote ? fundingQuote.private.paise : Math.round((activeFunding?.csr_inr ?? 0.0) * 100);
                const privInr = privPaise / 100;

                const capTopupApplied = fundingQuote ? fundingQuote.cap_topup.applied : (activeFunding?.farmer_capped ?? false);
                const capTopupPct = fundingQuote ? fundingQuote.cap_topup.percent : (activeFunding?.cap_topup_pct ?? 0.0);
                const capTopupPaise = fundingQuote ? fundingQuote.cap_topup.paise : Math.round((activeFunding?.cap_topup_inr ?? 0.0) * 100);
                const capTopupInr = capTopupPaise / 100;

                const farmerPct = fundingQuote ? fundingQuote.farmer.percent : (activeFunding?.farmer_pct ?? 100.0);
                const farmerPaise = fundingQuote ? fundingQuote.farmer.paise : Math.round((activeFunding?.farmer_inr ?? totalPrem) * 100);
                const farmerInr = farmerPaise / 100;

                const rawTotal = fundingQuote ? fundingQuote.raw_total_percent : (activeFunding?.raw_total_pct ?? 0.0);
                const isAdj = fundingQuote ? fundingQuote.adjusted : (activeFunding?.adjusted ?? false);
                const isCapOn = fundingQuote ? fundingQuote.cap_enabled : (activeFunding?.cap_enabled ?? false);
                const explanation = fundingQuote?.explanation || activeFunding?.explanation || 'Standard co-financing calculation';

                const selGov = allGovSchemes.find((s) => s.id === selectedGovSchemeId);
                const selPriv = allPrivSchemes.find((s) => s.id === selectedPrivateSchemeId);
                const govSchemeDisplay = fundingQuote?.government.scheme || selGov?.name || null;
                const privSchemeDisplay = fundingQuote?.private.scheme || selPriv?.name || null;

                // Aria-label built strictly from numbers
                const ariaSegments = [`Government ${govPct.toFixed(1)}%`, `Private ${privPct.toFixed(1)}%`];
                if (capTopupApplied && capTopupInr > 0) {
                  ariaSegments.push(`Cap top-up ${capTopupPct.toFixed(2)}%`);
                }
                ariaSegments.push(`Farmer ${farmerPct.toFixed(1)}%`);
                const barAriaLabel = ariaSegments.join(', ');

                return (
                  <div className="space-y-4 pt-2">
                    {/* Error State with Retry */}
                    {isFundingError && (
                      <div className="p-3 bg-red-50 border border-red-300 text-red-900 text-[12px] flex items-center justify-between rounded-xs">
                        <span>Failed to calculate server funding breakdown. Please try again.</span>
                        <button
                          type="button"
                          onClick={() => refetchFunding()}
                          className="px-3 py-1 bg-red-700 text-white font-medium text-[11px] rounded-xs hover:bg-red-800"
                        >
                          Retry
                        </button>
                      </div>
                    )}

                    {/* e. Notes area (only when relevant) */}
                    {/* Over-100% warning (role="alert", exact wording unchanged, no mention of minimum percentage) */}
                    {rawTotal > 100.0 && (
                      <div
                        role="alert"
                        className="p-4 bg-amber-50 border border-amber-300 text-amber-950 text-[12px] space-y-1 rounded-xs"
                      >
                        <div className="flex items-center gap-2 font-semibold">
                          <span aria-hidden="true" className="text-[15px]">⚠️</span>
                          <span className="font-serif uppercase tracking-tight">Contributions Exceed 100% of Premium</span>
                        </div>
                        <p className="leading-relaxed">
                          The schemes you selected add up to {rawTotal}%, which is more than 100% of the premium. Contributions will be adjusted so the total is exactly 100%. Your final share is shown below and in the next step.
                        </p>
                      </div>
                    )}

                    {/* Adjusted note */}
                    {isAdj && (
                      <div className="p-2.5 bg-amber-50/70 border border-amber-200 text-amber-900 text-[12px] rounded-xs flex items-center gap-2">
                        <span aria-hidden="true">ℹ️</span>
                        <span>Scheme contributions were adjusted to fit the premium.</span>
                      </div>
                    )}

                    {/* Cap applied note */}
                    {capTopupApplied && capTopupInr > 0 && (
                      <div className="p-2.5 bg-indigo-50/70 border border-indigo-200 text-indigo-900 text-[12px] rounded-xs flex items-center gap-2">
                        <span aria-hidden="true">⚖️</span>
                        <span>
                          Farmer contribution capped at {formatCurrencyPaisa(farmerInr)} ({formatCurrencyPaisa(meta.assumptions.farmer_cap_per_acre_inr)} per acre); Government top-up covers excess of {formatCurrencyPaisa(capTopupInr)}.
                        </span>
                      </div>
                    )}

                    {/* Main Field-Ledger Summary Card */}
                    <div className="bg-[var(--bg-subtle)] p-4 sm:p-5 border border-[var(--border-ledger)] space-y-4">
                      {/* a. Header Row */}
                      <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-[var(--border-ledger)]">
                        <div>
                          <h3 className="text-[13px] font-semibold uppercase tracking-wider text-[var(--ink-tertiary)]">
                            Server-Calculated Live Funding Summary
                          </h3>
                          <div className="text-[15px] font-semibold text-[var(--ink-primary)] mt-0.5">
                            Total premium {formatCurrencyPaisa(totalPrem)}
                          </div>
                        </div>

                        <div className="text-[12px]" aria-live="polite">
                          {isFundingFetching ? (
                            <span className="inline-flex items-center gap-1.5 px-2 py-0.5 bg-amber-50 text-amber-900 border border-amber-200 rounded-xs font-medium">
                              <span className="w-2.5 h-2.5 border-2 border-amber-800 border-t-transparent rounded-full animate-spin" aria-hidden="true" />
                              Updating...
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 bg-emerald-50 text-emerald-900 border border-emerald-200 rounded-xs font-medium">
                              <span aria-hidden="true">✓</span>
                              Up to date
                            </span>
                          )}
                        </div>
                      </div>

                      {/* b. Two selection chips */}
                      <div className="flex flex-wrap items-center gap-2 text-[12px]">
                        {!selectedGovSchemeId && !selectedPrivateSchemeId ? (
                          <span className="px-3 py-1 bg-white border border-[var(--border-ledger)] text-[var(--ink-secondary)] rounded-xs font-medium">
                            No scheme selected. You pay the full premium.
                          </span>
                        ) : (
                          <>
                            <span className="px-3 py-1 bg-white border border-[var(--border-ledger)] text-[var(--ink-primary)] rounded-xs font-medium flex items-center gap-1.5">
                              <span className="w-2 h-2 rounded-full bg-slate-800" aria-hidden="true" />
                              {selectedGovSchemeId
                                ? `Government: ${govSchemeDisplay || selectedGovSchemeId} (${govPct}%)`
                                : 'No government scheme'}
                            </span>
                            <span className="px-3 py-1 bg-white border border-[var(--border-ledger)] text-[var(--ink-primary)] rounded-xs font-medium flex items-center gap-1.5">
                              <span className="w-2 h-2 rounded-full bg-amber-600" aria-hidden="true" />
                              {selectedPrivateSchemeId
                                ? `Private: ${privSchemeDisplay || selectedPrivateSchemeId} (${privPct}%)`
                                : 'No private scheme'}
                            </span>
                          </>
                        )}
                      </div>

                      {/* c. One stacked bar (28-32px high, full width, monochrome pattern/hatch + colour) */}
                      <div
                        role="img"
                        aria-label={barAriaLabel}
                        className="h-8 w-full bg-stone-200 rounded-xs flex overflow-hidden border border-[var(--border-ledger)] text-[11px] font-mono font-bold text-white select-none"
                      >
                        {govPct > 0 && (
                          <div
                            style={{
                              width: `${Math.max(govPct, 8)}%`,
                              background: 'repeating-linear-gradient(0deg, #1e293b, #1e293b 4px, #334155 4px, #334155 6px)',
                            }}
                            className="flex items-center justify-center px-1 overflow-hidden transition-all shadow-inner"
                            title={`Government: ${govPct.toFixed(2)}% (${formatCurrencyPaisa(govInr)})`}
                          >
                            {govPct >= 16 && <span className="truncate">Govt {govPct.toFixed(1)}%</span>}
                          </div>
                        )}

                        {privPct > 0 && (
                          <div
                            style={{
                              width: `${Math.max(privPct, 8)}%`,
                              background: 'repeating-linear-gradient(45deg, #b45309, #b45309 6px, #d97706 6px, #d97706 12px)',
                            }}
                            className="flex items-center justify-center px-1 overflow-hidden transition-all shadow-inner"
                            title={`Private: ${privPct.toFixed(2)}% (${formatCurrencyPaisa(privInr)})`}
                          >
                            {privPct >= 16 && <span className="truncate">Priv {privPct.toFixed(1)}%</span>}
                          </div>
                        )}

                        {capTopupApplied && capTopupInr > 0 && (
                          <div
                            style={{
                              width: `${Math.max(capTopupPct, 8)}%`,
                              background: 'repeating-linear-gradient(-45deg, #4338ca, #4338ca 6px, #6366f1 6px, #6366f1 12px)',
                            }}
                            className="flex items-center justify-center px-1 overflow-hidden transition-all shadow-inner"
                            title={`Government Top-up: ${capTopupPct.toFixed(2)}% (${formatCurrencyPaisa(capTopupInr)})`}
                          >
                            {capTopupPct >= 16 && <span className="truncate">Top-up {capTopupPct.toFixed(1)}%</span>}
                          </div>
                        )}

                        {farmerPct > 0 && (
                          <div
                            style={{
                              width: `${Math.max(farmerPct, 8)}%`,
                              background: 'repeating-linear-gradient(90deg, #047857, #047857 4px, #059669 4px, #059669 8px)',
                            }}
                            className="flex items-center justify-center px-1 overflow-hidden transition-all shadow-inner"
                            title={`Farmer: ${farmerPct.toFixed(2)}% (${farmerInr === 0 ? 'No payment due' : formatCurrencyPaisa(farmerInr)})`}
                          >
                            {farmerPct >= 16 && <span className="truncate">Farmer {farmerPct.toFixed(1)}%</span>}
                          </div>
                        )}
                      </div>

                      {/* d. Legend / Table directly below the bar */}
                      {/* Desktop Table (hidden on 360px) */}
                      <div className="hidden sm:block overflow-x-auto bg-white border border-[var(--border-ledger)] rounded-xs">
                        <table className="w-full text-left text-[12px] border-collapse">
                          <thead>
                            <tr className="border-b border-[var(--border-ledger)] text-[11px] uppercase tracking-wider text-[var(--ink-tertiary)] bg-stone-50">
                              <th className="py-2.5 px-3 w-8" scope="col"><span className="sr-only">Swatch</span></th>
                              <th className="py-2.5 px-3 font-semibold" scope="col">Payer</th>
                              <th className="py-2.5 px-3 font-semibold" scope="col">Scheme</th>
                              <th className="py-2.5 px-3 text-right font-semibold" scope="col">Share of premium (%)</th>
                              <th className="py-2.5 px-3 text-right font-semibold" scope="col">Amount (INR)</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[var(--border-ledger)] font-mono text-[12px]">
                            {/* Row 1: Government scheme */}
                            <tr className="hover:bg-stone-50/50">
                              <td className="py-2 px-3">
                                <span
                                  className="inline-block w-3.5 h-3.5 border border-stone-500 rounded-xs shadow-xs"
                                  style={{ background: 'repeating-linear-gradient(0deg, #1e293b, #1e293b 3px, #334155 3px, #334155 5px)' }}
                                  aria-hidden="true"
                                />
                              </td>
                              <td className="py-2 px-3 font-sans font-medium text-[var(--ink-primary)]">Government scheme</td>
                              <td className="py-2 px-3 font-sans text-[var(--ink-secondary)] truncate max-w-xs">{govSchemeDisplay || '—'}</td>
                              <td className="py-2 px-3 text-right text-[var(--ink-primary)]">{govPct.toFixed(2)}%</td>
                              <td className="py-2 px-3 text-right font-semibold text-[var(--ink-primary)]">{formatCurrencyPaisa(govInr)}</td>
                            </tr>

                            {/* Row 2: Private scheme */}
                            <tr className="hover:bg-stone-50/50">
                              <td className="py-2 px-3">
                                <span
                                  className="inline-block w-3.5 h-3.5 border border-amber-600 rounded-xs shadow-xs"
                                  style={{ background: 'repeating-linear-gradient(45deg, #b45309, #b45309 4px, #d97706 4px, #d97706 8px)' }}
                                  aria-hidden="true"
                                />
                              </td>
                              <td className="py-2 px-3 font-sans font-medium text-[var(--ink-primary)]">Private scheme</td>
                              <td className="py-2 px-3 font-sans text-[var(--ink-secondary)] truncate max-w-xs">{privSchemeDisplay || '—'}</td>
                              <td className="py-2 px-3 text-right text-[var(--ink-primary)]">{privPct.toFixed(2)}%</td>
                              <td className="py-2 px-3 text-right font-semibold text-[var(--ink-primary)]">{formatCurrencyPaisa(privInr)}</td>
                            </tr>

                            {/* Row 3: Government top-up (per-acre cap) [only when applied] */}
                            {capTopupApplied && capTopupInr > 0 && (
                              <tr className="bg-indigo-50/40 hover:bg-indigo-50/60 text-indigo-950">
                                <td className="py-2 px-3">
                                  <span
                                    className="inline-block w-3.5 h-3.5 border border-indigo-500 rounded-xs shadow-xs"
                                    style={{ background: 'repeating-linear-gradient(-45deg, #4338ca, #4338ca 4px, #6366f1 4px, #6366f1 8px)' }}
                                    aria-hidden="true"
                                  />
                                </td>
                                <td className="py-2 px-3 font-sans font-medium text-indigo-950">Government top-up (per-acre cap)</td>
                                <td className="py-2 px-3 font-sans text-indigo-900">Statutory per-acre cap</td>
                                <td className="py-2 px-3 text-right font-mono text-indigo-950">{capTopupPct.toFixed(2)}%</td>
                                <td className="py-2 px-3 text-right font-semibold font-mono text-indigo-950">{formatCurrencyPaisa(capTopupInr)}</td>
                              </tr>
                            )}

                            {/* Row 4: Farmer (always visible, including when 0%) */}
                            <tr className="hover:bg-stone-50/50">
                              <td className="py-2 px-3">
                                <span
                                  className="inline-block w-3.5 h-3.5 border border-emerald-600 rounded-xs shadow-xs"
                                  style={{ background: 'repeating-linear-gradient(90deg, #047857, #047857 3px, #059669 3px, #059669 6px)' }}
                                  aria-hidden="true"
                                />
                              </td>
                              <td className="py-2 px-3 font-sans font-medium text-[var(--ink-primary)]">Farmer</td>
                              <td className="py-2 px-3 font-sans text-[var(--ink-secondary)]">—</td>
                              <td className="py-2 px-3 text-right text-[var(--ink-primary)]">{farmerPct.toFixed(2)}%</td>
                              <td className="py-2 px-3 text-right font-semibold text-[var(--ink-primary)]">
                                {farmerInr === 0 ? '₹0.00 (No farmer payment due)' : formatCurrencyPaisa(farmerInr)}
                              </td>
                            </tr>

                            {/* Row 5: Final Total Row (sum equals premium) */}
                            <tr className="bg-stone-100 font-bold border-t-2 border-[var(--border-ledger)] text-[var(--ink-primary)]">
                              <td className="py-2 px-3"></td>
                              <td className="py-2 px-3 font-sans">Total</td>
                              <td className="py-2 px-3 font-sans">—</td>
                              <td className="py-2 px-3 text-right">100.00%</td>
                              <td className="py-2 px-3 text-right">{formatCurrencyPaisa(totalPrem)}</td>
                            </tr>
                          </tbody>
                        </table>
                      </div>

                      {/* h. At 360px: stacked cards layout (nothing scrolls horizontally) */}
                      <div className="sm:hidden space-y-2">
                        {/* Government Card */}
                        <div className="p-3 bg-white border border-[var(--border-ledger)] rounded-xs space-y-1 text-[12px]">
                          <div className="flex items-center justify-between">
                            <div className="flex items-center gap-1.5 font-medium text-[var(--ink-primary)]">
                              <span
                                className="inline-block w-3 h-3 border border-stone-500 rounded-xs"
                                style={{ background: 'repeating-linear-gradient(0deg, #1e293b, #1e293b 3px, #334155 3px, #334155 5px)' }}
                                aria-hidden="true"
                              />
                              <span>Government scheme</span>
                            </div>
                            <span className="font-mono font-bold text-[var(--ink-primary)]">{formatCurrencyPaisa(govInr)}</span>
                          </div>
                          <div className="flex items-center justify-between text-[11px] text-[var(--ink-secondary)]">
                            <span className="truncate max-w-[180px]">{govSchemeDisplay || 'No scheme selected'}</span>
                            <span className="font-mono">{govPct.toFixed(2)}%</span>
                          </div>
                        </div>

                        {/* Private Card */}
                        <div className="p-3 bg-white border border-[var(--border-ledger)] rounded-xs space-y-1 text-[12px]">
                          <div className="flex items-center justify-between">
                            <div className="flex items-center gap-1.5 font-medium text-[var(--ink-primary)]">
                              <span
                                className="inline-block w-3 h-3 border border-amber-600 rounded-xs"
                                style={{ background: 'repeating-linear-gradient(45deg, #b45309, #b45309 4px, #d97706 4px, #d97706 8px)' }}
                                aria-hidden="true"
                              />
                              <span>Private scheme</span>
                            </div>
                            <span className="font-mono font-bold text-[var(--ink-primary)]">{formatCurrencyPaisa(privInr)}</span>
                          </div>
                          <div className="flex items-center justify-between text-[11px] text-[var(--ink-secondary)]">
                            <span className="truncate max-w-[180px]">{privSchemeDisplay || 'No scheme selected'}</span>
                            <span className="font-mono">{privPct.toFixed(2)}%</span>
                          </div>
                        </div>

                        {/* Top-up Card (if applied) */}
                        {capTopupApplied && capTopupInr > 0 && (
                          <div className="p-3 bg-indigo-50/60 border border-indigo-200 rounded-xs space-y-1 text-[12px]">
                            <div className="flex items-center justify-between">
                              <div className="flex items-center gap-1.5 font-medium text-indigo-950">
                                <span
                                  className="inline-block w-3 h-3 border border-indigo-500 rounded-xs"
                                  style={{ background: 'repeating-linear-gradient(-45deg, #4338ca, #4338ca 4px, #6366f1 4px, #6366f1 8px)' }}
                                  aria-hidden="true"
                                />
                                <span>Government top-up</span>
                              </div>
                              <span className="font-mono font-bold text-indigo-950">{formatCurrencyPaisa(capTopupInr)}</span>
                            </div>
                            <div className="flex items-center justify-between text-[11px] text-indigo-800">
                              <span>Statutory per-acre cap</span>
                              <span className="font-mono">{capTopupPct.toFixed(2)}%</span>
                            </div>
                          </div>
                        )}

                        {/* Farmer Card (always visible) */}
                        <div className="p-3 bg-white border border-[var(--border-ledger)] rounded-xs space-y-1 text-[12px]">
                          <div className="flex items-center justify-between">
                            <div className="flex items-center gap-1.5 font-medium text-[var(--ink-primary)]">
                              <span
                                className="inline-block w-3 h-3 border border-emerald-600 rounded-xs"
                                style={{ background: 'repeating-linear-gradient(90deg, #047857, #047857 3px, #059669 3px, #059669 6px)' }}
                                aria-hidden="true"
                              />
                              <span>Farmer</span>
                            </div>
                            <span className="font-mono font-bold text-[var(--ink-primary)]">
                              {farmerInr === 0 ? '₹0.00 (No farmer payment due)' : formatCurrencyPaisa(farmerInr)}
                            </span>
                          </div>
                          <div className="flex items-center justify-between text-[11px] text-[var(--ink-secondary)]">
                            <span>Net payable</span>
                            <span className="font-mono">{farmerPct.toFixed(2)}%</span>
                          </div>
                        </div>

                        {/* Total Card */}
                        <div className="p-3 bg-stone-100 border border-[var(--border-ledger)] rounded-xs flex items-center justify-between text-[12px] font-bold text-[var(--ink-primary)]">
                          <span>Total (100.00%)</span>
                          <span className="font-mono">{formatCurrencyPaisa(totalPrem)}</span>
                        </div>
                      </div>

                      {/* f. Expandable "How this was calculated" section */}
                      <details className="text-[12px] text-[var(--ink-secondary)] bg-white border border-[var(--border-ledger)] p-3 rounded-xs group">
                        <summary className="font-medium text-[var(--ink-primary)] cursor-pointer select-none flex items-center justify-between">
                          <span>How this was calculated</span>
                          <span className="text-[10px] text-[var(--ink-tertiary)] group-open:rotate-180 transition-transform">▼</span>
                        </summary>
                        <div className="mt-3 pt-2.5 border-t border-[var(--border-ledger)] space-y-1.5 font-mono text-[11px]">
                          <div>Raw total of selected shares: <strong>{rawTotal}%</strong></div>
                          <div>Adjusted: <strong>{isAdj ? 'Yes' : 'No'}</strong></div>
                          <div>Cap enabled: <strong>{isCapOn ? 'Yes' : 'No'}</strong></div>
                          <div className="pt-1 font-sans text-[11px] text-[var(--ink-secondary)]">
                            Formula used: {explanation}
                          </div>
                        </div>
                      </details>
                    </div>
                  </div>
                );
              })()}

              {/* g. Step Navigation Controls */}
              <div className="pt-4 border-t border-[var(--border-ledger)] flex items-center justify-between">
                <button
                  type="button"
                  onClick={() => setCurrentStep(3)}
                  className="py-2 px-4 border border-[var(--border-ledger)] bg-white text-[var(--ink-secondary)] hover:text-[var(--ink-primary)] text-[13px] font-medium"
                >
                  &larr; Back to Risk &amp; Premium
                </button>

                <button
                  type="button"
                  onClick={() => setCurrentStep(5)}
                  disabled={isFundingFetching || isFundingError}
                  className="py-2.5 px-6 bg-[var(--ink-primary)] text-white hover:bg-stone-800 text-[13px] font-medium rounded-xs flex items-center gap-2 disabled:opacity-50"
                >
                  <span>Proceed to Funding &amp; Instalments</span>
                  <span>&rarr;</span>
                </button>
              </div>
            </div>
          </div>
        )}

        {/* =========================================================================
            STEP 5: FUNDING SPLIT & INSTALMENT SCHEDULE
            ========================================================================= */}
        {currentStep === 5 && quote && activeFunding && dynamicAmortisation && (
          <div className="max-w-4xl mx-auto space-y-6">
            <div className="bg-[var(--bg-surface)] p-6 border border-[var(--border-ledger)] space-y-6">
                {/* Step Header */}
                {quote.is_backtest && (
                  <div className="p-3 bg-amber-50 border border-amber-300 text-amber-900 rounded-xs flex items-center justify-between text-[13px] font-medium">
                    <div className="flex items-center gap-2">
                      <span className="font-mono" aria-hidden="true">⚠️</span>
                      <span><strong>{quote.backtest_label || 'Backtest, not issuable'}</strong> &mdash; Historical backtest quotes cannot be bound into policies.</span>
                    </div>
                    <span className="text-[11px] font-mono uppercase px-2 py-0.5 bg-amber-200/60 rounded-xs">
                      Issuance Blocked
                    </span>
                  </div>
                )}
                <div className="pb-4 border-b border-[var(--border-ledger)]">
                  <h2 className="font-serif font-semibold text-[18px] text-[var(--ink-primary)]">
                    Step 5: Multi-Party Funding Architecture &amp; Instalment Financing
                  </h2>
                <p className="text-[13px] text-[var(--ink-secondary)] mt-0.5">
                  Gross Commercial Premium: <strong className="font-mono font-semibold text-[var(--ink-primary)]">{formatCurrencyPaisa(quote.gross_premium_inr)}</strong> &mdash; Distributed across Government, Private Sponsor, and Producer Group.
                </p>
              </div>

              {/* Selected Schemes Label Box */}
              <div className="p-3 bg-[var(--bg-subtle)] border border-[var(--border-ledger)] flex flex-wrap items-center justify-between gap-3 text-[12px]">
                <div className="space-y-0.5">
                  <span className="text-[10px] uppercase font-mono tracking-wider text-[var(--ink-tertiary)] block">
                    Selected Schemes
                  </span>
                  <div className="flex flex-wrap items-center gap-3 font-medium text-[var(--ink-primary)]">
                    <span>
                      <strong>Government:</strong> {activeFunding.gov_name || selectedGovSchemeId || 'None'}
                    </span>
                    <span className="text-stone-300" aria-hidden="true">|</span>
                    <span>
                      <strong>Private / Sponsor:</strong> {activeFunding.priv_name || selectedPrivateSchemeId || 'None'}
                    </span>
                  </div>
                </div>

                <button
                  type="button"
                  onClick={() => setCurrentStep(3)}
                  className="text-[11px] underline text-[var(--ink-secondary)] hover:text-[var(--ink-primary)]"
                >
                  Change schemes &rarr;
                </button>
              </div>

              {/* Adjustment Note if scaled */}
              {activeFunding.adjusted && (
                <div className="p-3 bg-amber-50 border border-amber-300 text-[12px] text-amber-950 font-medium rounded-xs">
                  Scheme contributions were adjusted to fit the premium.
                </div>
              )}

              {/* 1. Proportional Stacked Bar with Exact INR and Percentages */}
              <div className="space-y-3">
                <h3 className="text-[12px] font-semibold uppercase tracking-wider text-[var(--ink-tertiary)]">
                  Multi-Party Premium Funding Distribution
                </h3>

                {/* Horizontal Stacked Bar */}
                <div
                  role="img"
                  aria-label={`Funding split: Government ${activeFunding.govt_pct}%, Sponsor ${activeFunding.csr_pct}%, Farmer ${activeFunding.farmer_pct}%`}
                  className="h-8 w-full bg-stone-200 rounded-xs flex overflow-hidden border border-[var(--border-ledger)] text-[11px] font-mono font-bold text-white select-none"
                >
                  {/* Government Segment */}
                  {activeFunding.govt_pct > 0 && (
                    <div
                      style={{ width: `${activeFunding.govt_pct}%` }}
                      className="bg-stone-700 flex items-center justify-center px-1 overflow-hidden transition-all"
                      title={`Government: ${activeFunding.govt_pct}% (${formatCurrencyPaisa(activeFunding.govt_inr)})`}
                    >
                      <span className="truncate">Govt {activeFunding.govt_pct}%</span>
                    </div>
                  )}

                  {/* Sponsor Segment */}
                  {activeFunding.csr_pct > 0 && (
                    <div
                      style={{ width: `${activeFunding.csr_pct}%` }}
                      className="bg-amber-700 flex items-center justify-center px-1 overflow-hidden transition-all"
                      title={`Sponsor: ${activeFunding.csr_pct}% (${formatCurrencyPaisa(activeFunding.csr_inr)})`}
                    >
                      <span className="truncate">Sponsor {activeFunding.csr_pct}%</span>
                    </div>
                  )}

                  {/* Farmer Segment */}
                  <div
                    style={{ width: `${Math.max(activeFunding.farmer_pct, 2)}%` }}
                    className="bg-emerald-700 flex items-center justify-center px-1 overflow-hidden transition-all"
                    title={`Farmer: ${activeFunding.farmer_pct}% (${formatCurrencyPaisa(activeFunding.farmer_inr)})`}
                  >
                    <span className="truncate">{activeFunding.farmer_pct}%</span>
                  </div>
                </div>

                {/* Legend & Exact Monetary Split Cards */}
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-1">
                  <div className="p-3 bg-stone-50 border border-[var(--border-ledger)]">
                    <div className="flex items-center gap-1.5 mb-1">
                      <span className="w-2.5 h-2.5 bg-stone-700 inline-block rounded-xs" />
                      <span className="text-[11px] font-medium uppercase text-[var(--ink-tertiary)]">Government Subsidy</span>
                    </div>
                    <div className="text-[16px] font-bold font-mono text-[var(--ink-primary)]">
                      {formatCurrencyPaisa(activeFunding.govt_inr)}
                    </div>
                    <div className="text-[11px] text-[var(--ink-secondary)]">
                      {activeFunding.govt_pct}% share (Residual balance absorption)
                    </div>
                  </div>

                  <div className="p-3 bg-amber-50/50 border border-amber-200">
                    <div className="flex items-center gap-1.5 mb-1">
                      <span className="w-2.5 h-2.5 bg-amber-700 inline-block rounded-xs" />
                      <span className="text-[11px] font-medium uppercase text-amber-900">Sponsor Contribution</span>
                    </div>
                    <div className="text-[16px] font-bold font-mono text-amber-900">
                      {formatCurrencyPaisa(activeFunding.csr_inr)}
                    </div>
                    <div className="text-[11px] text-amber-800">
                      {activeFunding.csr_pct}% share (Private / sponsor contribution)
                    </div>
                  </div>

                  <div className="p-3 bg-emerald-50/50 border border-emerald-200">
                    <div className="flex items-center gap-1.5 mb-1">
                      <span className="w-2.5 h-2.5 bg-emerald-700 inline-block rounded-xs" />
                      <span className="text-[11px] font-medium uppercase text-emerald-900">Farmer Net Payment</span>
                    </div>
                    <div className="text-[16px] font-bold font-mono text-emerald-900">
                      {formatCurrencyPaisa(activeFunding.farmer_inr)}
                    </div>
                    <div className="text-[11px] text-emerald-800">
                      {activeFunding.farmer_pct}% share ({quote.total_sum_insured_inr ? roundRatio(activeFunding.farmer_inr / quote.total_sum_insured_inr * 100) : 0}% of Sum Insured)
                    </div>
                  </div>
                </div>

                {/* Farmer Cap Note */}
                <div className="p-3 bg-white border border-[var(--border-ledger)] text-[12px] leading-relaxed">
                  {activeFunding.farmer_capped ? (
                    <p className="text-[var(--accent-ochre-dark)] font-medium">
                      <strong>Configured Farmer Cap Applied:</strong> Farmer contribution is capped at{' '}
                      <strong>{formatCurrencyPaisa(meta.assumptions.farmer_cap_per_acre_inr)}/acre</strong> (total <strong>{formatCurrencyPaisa(quote.area_acres * meta.assumptions.farmer_cap_per_acre_inr)}</strong>).
                      The government subsidy absorbs the excess uncapped remainder.
                    </p>
                  ) : (
                    <p className="text-[var(--ink-secondary)]">
                      <strong>Farmer Cap Did Not Bind:</strong> Farmer contribution of{' '}
                      <strong>{formatCurrencyPaisa(activeFunding.farmer_inr)}</strong>
                      {meta.assumptions.farmer_cap_enabled ? (
                        <> is within the configured cap of <strong>{formatCurrencyPaisa(quote.area_acres * meta.assumptions.farmer_cap_per_acre_inr)}</strong> ({formatCurrencyPaisa(meta.assumptions.farmer_cap_per_acre_inr)}/acre)</>
                      ) : null}
                      ; standard {activeFunding.farmer_pct}% share applies.
                    </p>
                  )}
                </div>
              </div>

              {activeFunding.farmer_inr === 0 ? (
                <div className="p-4 bg-emerald-50 border border-emerald-300 text-emerald-950 font-medium rounded-xs space-y-1">
                  <div className="font-semibold text-[13px]">No farmer payment due</div>
                  <p className="text-[12px] text-emerald-800">
                    The premium is fully covered by selected schemes. No farmer payment or financing instalments are due.
                  </p>
                </div>
              ) : (
                <>
                  {/* 2. Financing Term and Rate Selectors */}
                  <div className="p-4 bg-[var(--bg-subtle)] border border-[var(--border-ledger)] space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-ledger)] pb-2.5">
                      <h3 className="text-[12px] font-semibold uppercase tracking-wider text-[var(--ink-tertiary)]">
                        Premium Financing Schedule
                      </h3>
                      <span className="text-[11px] font-mono text-[var(--ink-secondary)]">
                        Capped Rate Ceiling: {meta.assumptions.instalment_rate_cap_pct.toFixed(1)}% p.a.
                      </span>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-[13px]">
                      <div>
                        <label htmlFor="financing-term" className="block text-[11px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                          Financing Term (Monthly Instalments)
                        </label>
                        <select
                          id="financing-term"
                          value={financingInstalments}
                          onChange={(e) => setFinancingInstalments(parseInt(e.target.value))}
                          className="w-full bg-white border border-[var(--border-ledger)] px-3 py-2 text-[13px] font-mono font-medium"
                        >
                          {meta.financing_term_options.map((nTerm) => (
                            <option key={nTerm} value={String(nTerm)}>
                              {nTerm === 1 ? '1 Month (Lump-Sum Payment)' : `${nTerm} Monthly Instalments`}
                            </option>
                          ))}
                        </select>
                      </div>

                      <div>
                        <label htmlFor="financing-rate" className="block text-[11px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                          Annual Financing Interest Rate (% p.a.)
                        </label>
                        <select
                          id="financing-rate"
                          value={financingRatePct}
                          onChange={(e) => setFinancingRatePct(parseFloat(e.target.value))}
                          className="w-full bg-white border border-[var(--border-ledger)] px-3 py-2 text-[13px] font-mono font-medium"
                        >
                          {meta.financing_rate_options.map((opt) => (
                            <option key={opt.rate_pct} value={String(opt.rate_pct)}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>
                  </div>

                  {/* 3. Verifiable Instalment Table with Total Interest */}
                  <div className="space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h3 className="text-[12px] font-semibold uppercase tracking-wider text-[var(--ink-tertiary)]">
                        Farmer Instalment Schedule &amp; Amortisation Table
                      </h3>
                      <span className="text-[11px] font-mono font-semibold text-emerald-900 bg-emerald-50 px-2 py-0.5 border border-emerald-200 rounded-xs">
                        Total Financing Interest: {formatCurrencyPaisa(dynamicAmortisation.total_interest_inr)}
                      </span>
                    </div>

                    <div className="overflow-x-auto">
                      <table className="w-full text-[12px] tabular-nums border border-[var(--border-ledger)]">
                        <thead className="bg-[var(--bg-subtle)] text-[11px] text-[var(--ink-tertiary)] uppercase">
                          <tr>
                            <th className="py-2 px-3 text-left">Instalment</th>
                            <th className="py-2 px-3 text-left">Due Window</th>
                            <th className="py-2 px-3 text-right">Opening Bal (₹)</th>
                            <th className="py-2 px-3 text-right">Principal (₹)</th>
                            <th className="py-2 px-3 text-right">Interest (₹)</th>
                            <th className="py-2 px-3 text-right">Payment Amount (₹)</th>
                            <th className="py-2 px-3 text-right">Closing Bal (₹)</th>
                            <th className="py-2 px-3 text-center">Status</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[var(--border-ledger)] font-mono text-[12px]">
                          {dynamicAmortisation.schedule.map((row) => (
                            <tr key={row.instalment_no} className="hover:bg-stone-50">
                              <td className="py-2 px-3 font-sans font-medium">#{row.instalment_no}</td>
                              <td className="py-2 px-3 font-sans">{row.due_month}</td>
                              <td className="py-2 px-3 text-right">{formatCurrencyPaisa(row.opening_balance_inr)}</td>
                              <td className="py-2 px-3 text-right">{formatCurrencyPaisa(row.principal_inr)}</td>
                              <td className="py-2 px-3 text-right text-[var(--ink-tertiary)]">{formatCurrencyPaisa(row.interest_inr)}</td>
                              <td className="py-2 px-3 text-right font-bold text-[var(--ink-primary)]">{formatCurrencyPaisa(row.amount_inr)}</td>
                              <td className="py-2 px-3 text-right">{formatCurrencyPaisa(row.closing_balance_inr)}</td>
                              <td className="py-2 px-3 text-center font-sans text-[11px]">
                                <span className="px-1.5 py-0.5 bg-stone-100 text-stone-700 rounded-xs">
                                  {row.status}
                                </span>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                        <tfoot className="bg-[var(--bg-subtle)] font-mono font-bold text-[12px] border-t border-[var(--border-ledger)]">
                          <tr>
                            <td colSpan={3} className="py-2 px-3 font-sans uppercase text-[11px] text-[var(--ink-tertiary)]">
                              Schedule Totals:
                            </td>
                            <td className="py-2 px-3 text-right">{formatCurrencyPaisa(dynamicAmortisation.total_principal_inr)}</td>
                            <td className="py-2 px-3 text-right text-[var(--accent-ochre-dark)]">{formatCurrencyPaisa(dynamicAmortisation.total_interest_inr)}</td>
                            <td className="py-2 px-3 text-right text-[var(--ink-primary)]">{formatCurrencyPaisa(dynamicAmortisation.total_payments_inr)}</td>
                            <td className="py-2 px-3 text-right">₹0.00</td>
                            <td className="py-2 px-3 text-center font-sans text-[11px] text-emerald-800">Fully Amortised</td>
                          </tr>
                        </tfoot>
                      </table>
                    </div>

                    <p className="text-[11px] text-[var(--ink-tertiary)]">
                      * <strong>Mid-Season Claim Covenant:</strong> Unpaid future instalments at trigger time are deducted from the claim settlement without cancelling or invalidating insurance cover.
                    </p>
                  </div>
                </>
              )}

              {/* 4. Issue Policy Action Card */}
              <div className="p-5 bg-[var(--bg-subtle)] border border-[var(--border-ledger)] space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-4">
                  {displayPolicyId ? (
                    <div className="w-full p-4 bg-emerald-50 border border-emerald-300 text-emerald-900 text-[13px] flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <span className="font-bold text-[15px] block font-serif">Simulated Policy Bound Successfully!</span>
                        <span className="font-mono text-[13px]">
                          Policy ID: <strong className="font-bold">{displayPolicyId}</strong> | Status: Active
                        </span>
                      </div>
                      <Link
                        to="/policies"
                        className="py-1.5 px-4 bg-emerald-800 text-white hover:bg-emerald-900 font-medium text-[12px] rounded-xs"
                      >
                        View in Policy Register &rarr;
                      </Link>
                    </div>
                  ) : (
                    <>
                      <div>
                        <span className="font-bold text-[14px] font-serif text-[var(--ink-primary)] block">
                          Final Policy Inception Binding
                        </span>
                        <p className="text-[12px] text-[var(--ink-secondary)]">
                          Locks quote <code className="font-mono">{quote.quote_id}</code> and co-financing scheme selections into SQLite registry.
                        </p>
                      </div>

                      <button
                        type="button"
                        onClick={() =>
                          issueMutation.mutate({
                            quote_id: quote.quote_id,
                            government_scheme_id: selectedGovSchemeId || undefined,
                            private_scheme_id: selectedPrivateSchemeId || undefined,
                          })
                        }
                        disabled={issueMutation.isPending || quote.is_backtest}
                        className="py-2.5 px-6 bg-emerald-800 hover:bg-emerald-900 text-white font-medium text-[13px] rounded-xs transition-colors flex items-center gap-2 disabled:opacity-50"
                        title={quote.is_backtest ? "Historical backtests cannot be issued" : undefined}
                      >
                        {issueMutation.isPending ? (
                          <>
                            <span className="inline-block w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                            <span>Binding Policy to SQLite...</span>
                          </>
                        ) : (
                          <>
                            <span>Issue Simulated Policy</span>
                            <span>&rarr;</span>
                          </>
                        )}
                      </button>
                    </>
                  )}
                </div>

                {issueMutation.isError && (
                  <p className="text-[12px] text-[var(--hazard-critical)] font-medium">
                    {issueMutation.error?.message || 'Policy binding failed.'}
                  </p>
                )}
              </div>

              {/* Step Navigation Controls */}
              <div className="pt-4 border-t border-[var(--border-ledger)] flex items-center justify-between">
                <button
                  type="button"
                  onClick={() => setCurrentStep(4)}
                  className="py-2 px-4 border border-[var(--border-ledger)] bg-white text-[var(--ink-secondary)] hover:text-[var(--ink-primary)] text-[13px] font-medium"
                >
                  &larr; Back to Scheme Selection
                </button>

                <button
                  type="button"
                  onClick={() => {
                    setIssuedPolicyId(null);
                    setCurrentStep(1);
                  }}
                  className="text-[12px] underline text-[var(--ink-secondary)] hover:text-[var(--ink-primary)]"
                >
                  Start New Quote
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
};

function roundRatio(num: number): number {
  return Math.round(num * 100) / 100;
}
