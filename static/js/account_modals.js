/* Edit details, change password, first-time details and WhatsApp number check.
   Markup: templates/_partials/account_modals.html */
(function () {
  const CSRF = document.querySelector('meta[name="csrf-token"]').content;

  function initProfileControls() {
    if (window.profileControlsInitialized) return;
    window.profileControlsInitialized = true;
    const dropdown = document.getElementById('profileDropdown');

    const editProfileModal = document.getElementById('editProfileModal');
    const btnOpenEditProfile = document.getElementById('btnOpenEditProfileModal');

    if (btnOpenEditProfile && editProfileModal) {
      btnOpenEditProfile.addEventListener('click', () => {
        if (dropdown) dropdown.classList.add('hidden');
        editProfileModal.classList.remove('hidden');
      });
    }

    const changePasswordModal = document.getElementById('changePasswordModal');
    const btnOpenChangePassword = document.getElementById('btnOpenChangePasswordModal');

    if (btnOpenChangePassword && changePasswordModal) {
      btnOpenChangePassword.addEventListener('click', () => {
        if (dropdown) dropdown.classList.add('hidden');
        changePasswordModal.classList.remove('hidden');
      });
    }

    // Password strength & visibility toggles in modal
    const modalNewPw = document.getElementById('modal_new_password');
    const modalStrengthBar = document.getElementById('modalStrengthBar');
    const modalStrengthLabel = document.getElementById('modalStrengthLabel');

    if (modalNewPw) {
      modalNewPw.addEventListener('input', function() {
        const pw = this.value;
        let score = 0;
        if (pw.length >= 10)  score++;
        if (pw.length >= 14) score++;
        if (/[A-Z]/.test(pw)) score++;
        if (/[0-9]/.test(pw)) score++;
        if (/[^A-Za-z0-9]/.test(pw)) score++;

        const pct   = (score / 5) * 100;
        const color = score <= 1 ? '#B91C1C' : score <= 3 ? '#B45309' : '#015D47';
        const label = score <= 1 ? 'Weak: use 10 or more letters, a capital and a number' : score <= 3 ? 'Fair' : score === 4 ? 'Good' : 'Strong';

        if (modalStrengthBar) {
          modalStrengthBar.style.width = pct + '%';
          modalStrengthBar.style.background = color;
        }
        if (modalStrengthLabel) {
          modalStrengthLabel.textContent = pw.length ? label : '';
          modalStrengthLabel.style.color = color;
        }
      });
    }

    const modalConfirmPw = document.getElementById('modal_confirm_password');
    const modalMatchError = document.getElementById('modalMatchError');
    const modalChangePwBtn = document.getElementById('modalChangePwBtn');

    function validateModalPwMatch() {
      if (!modalConfirmPw || !modalNewPw) return;
      const mismatch = modalConfirmPw.value.length > 0 && modalNewPw.value !== modalConfirmPw.value;
      if (modalMatchError) modalMatchError.classList.toggle('hidden', !mismatch);
      if (modalChangePwBtn) modalChangePwBtn.disabled = mismatch;
    }

    if (modalNewPw) modalNewPw.addEventListener('input', validateModalPwMatch);
    if (modalConfirmPw) modalConfirmPw.addEventListener('input', validateModalPwMatch);

    function toggleModalPwVis(inputId, iconId) {
      const input = document.getElementById(inputId);
      const icon = document.getElementById(iconId);
      if (input && icon) {
        if (input.type === 'password') {
          input.type = 'text';
          icon.textContent = 'visibility_off';
        } else {
          input.type = 'password';
          icon.textContent = 'visibility';
        }
      }
    }

    const eye0Btn = document.getElementById('btn-modal-eye0');
    if (eye0Btn) eye0Btn.addEventListener('click', () => toggleModalPwVis('modal_current_password', 'modal-eye0'));
    const eye1Btn = document.getElementById('btn-modal-eye1');
    if (eye1Btn) eye1Btn.addEventListener('click', () => toggleModalPwVis('modal_new_password', 'modal-eye1'));
    const eye2Btn = document.getElementById('btn-modal-eye2');
    if (eye2Btn) eye2Btn.addEventListener('click', () => toggleModalPwVis('modal_confirm_password', 'modal-eye2'));

    // Change Password Form AJAX submit
    const changePasswordForm = document.getElementById('changePasswordFormModal');
    if (changePasswordForm) {
      changePasswordForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const btn = document.getElementById('modalChangePwBtn');
        const currentVal = document.getElementById('modal_current_password')?.value;
        const newVal = modalNewPw.value;
        const confirmVal = modalConfirmPw.value;

        btn.disabled = true;
        const origText = btn.textContent;
        btn.textContent = 'Saving…';

        try {
          const response = await fetch('/settings/change-password', {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              'Accept': 'application/json',
              'X-CSRFToken': CSRF
            },
            body: JSON.stringify({
              current_password: currentVal,
              new_password: newVal,
              confirm_password: confirmVal
            })
          });
          const data = await response.json();
          if (response.ok) {
            window.showToast('Password changed');
            changePasswordForm.reset();
            if (modalStrengthBar) modalStrengthBar.style.width = '0%';
            if (modalStrengthLabel) modalStrengthLabel.textContent = '';
            changePasswordModal.classList.add('hidden');
          } else {
            window.showToast(data.error || 'Could not change the password.', 'error');
          }
        } catch (err) {
          window.showToast('No connection. The password was not changed.', 'error');
        } finally {
          btn.disabled = false;
          btn.textContent = origText;
        }
      });
    }

    // Profile Edit Form AJAX submit
    const editProfileForm = document.getElementById('editProfileForm');
    if (editProfileForm) {
      editProfileForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const submitBtn = editProfileForm.querySelector('button[type="submit"]');
        const origText = submitBtn.textContent;
        submitBtn.disabled = true;
        submitBtn.textContent = 'Saving…';

        const formData = new FormData(editProfileForm);
        const postData = {};
        formData.forEach((val, key) => { postData[key] = val; });

        try {
          const response = await fetch('/settings/update-profile', {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              'Accept': 'application/json',
              'X-CSRFToken': CSRF
            },
            body: JSON.stringify(postData)
          });
          const data = await response.json();
          if (response.ok) {
            window.showToast(data.message || 'Details saved');
            const passwordField = document.getElementById('ep_password');
            if (passwordField) passwordField.value = '';
            
            // Dynamically update UI
            const displayNameSpan = document.getElementById('nav-display-name-span');
            if (displayNameSpan) displayNameSpan.textContent = data.user.display_name || data.user.username.split('@')[0];
            
            const dropDisplayName = document.getElementById('dropdown-display-name');
            if (dropDisplayName) dropDisplayName.textContent = data.user.display_name || data.user.username.split('@')[0];
            
            const dropUsername = document.getElementById('dropdown-username');
            if (dropUsername) dropUsername.textContent = data.user.username;
            
            const dropPhone = document.getElementById('dropdown-phone');
            if (dropPhone) dropPhone.textContent = data.user.phone_number || 'Not added';

            const dropUpi = document.getElementById('dropdown-upi');
            if (dropUpi) dropUpi.textContent = data.user.upi_id || 'Not added';

            const badgeVerified = document.getElementById('dropdown-phone-badge-verified');
            const badgePending = document.getElementById('dropdown-phone-badge-pending');
            const modalBadge = document.getElementById('modal-verification-badge');
            
            if (data.user.phone_verified) {
              badgeVerified?.classList.remove('hidden');
              badgePending?.classList.add('hidden');
              modalBadge?.classList.remove('hidden');
            } else {
              badgeVerified?.classList.add('hidden');
              if (data.user.phone_number) {
                badgePending?.classList.remove('hidden');
              } else {
                badgePending?.classList.add('hidden');
              }
              modalBadge?.classList.add('hidden');
            }

            editProfileModal.classList.add('hidden');
          } else {
            window.showToast(data.error || 'Could not save your details.', 'error');
          }
        } catch (err) {
          window.showToast('No connection. Your details were not saved.', 'error');
        } finally {
          submitBtn.disabled = false;
          submitBtn.textContent = origText;
        }
      });
    }

    // ── Teacher Onboarding Pop-up Form AJAX Submit ──────────────────────
    const onboardingProfileModal = document.getElementById('onboardingProfileModal');
    const onboardingProfileForm = document.getElementById('onboardingProfileForm');
    const btnSkipOnboarding = document.getElementById('btn-skip-onboarding');

    if (btnSkipOnboarding && onboardingProfileModal) {
      btnSkipOnboarding.addEventListener('click', () => {
        onboardingProfileModal.classList.add('hidden');
      });
    }

    if (onboardingProfileForm && onboardingProfileModal) {
      onboardingProfileForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const submitBtn = document.getElementById('btn-save-onboarding');
        const origContent = submitBtn.innerHTML;
        submitBtn.disabled = true;
        submitBtn.innerHTML = 'Saving…';

        const formData = new FormData(onboardingProfileForm);
        const postData = {};
        formData.forEach((val, key) => { postData[key] = val; });

        try {
          const response = await fetch('/settings/update-profile', {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              'Accept': 'application/json',
              'X-CSRFToken': CSRF
            },
            body: JSON.stringify(postData)
          });
          const data = await response.json();
          if (response.ok && data.success) {
            if (typeof window.showToast === 'function') {
              window.showToast(data.message || 'All set. Welcome to TutorTrack.');
            }

            // Dynamically update UI
            const displayNameSpan = document.getElementById('nav-display-name-span');
            if (displayNameSpan && data.user.display_name) {
              displayNameSpan.textContent = data.user.display_name;
            }
            const dropDisplayName = document.getElementById('dropdown-display-name');
            if (dropDisplayName && data.user.display_name) {
              dropDisplayName.textContent = data.user.display_name;
            }
            const dropUpi = document.getElementById('dropdown-upi');
            if (dropUpi && data.user.upi_id) {
              dropUpi.textContent = data.user.upi_id;
            }

            // Close onboarding modal
            onboardingProfileModal.classList.add('hidden');
          } else {
            if (typeof window.showToast === 'function') {
              window.showToast(data.error || 'Could not save your details.', 'error');
            }
          }
        } catch (err) {
          console.error('Onboarding profile submit error:', err);
          if (typeof window.showToast === 'function') {
            window.showToast('No connection. Your details were not saved.', 'error');
          }
        } finally {
          submitBtn.disabled = false;
          submitBtn.innerHTML = origContent;
        }
      });
    }

    // WhatsApp OTP Flow in Modal
    const modalSendOtpBtn = document.getElementById('modal-send-otp-btn');
    const modalVerifyOtpBtn = document.getElementById('modal-verify-otp-btn');
    const modalPhoneInput = document.getElementById('modal-phone-input');
    const modalCountryCodeSelect = document.getElementById('modal_country_code');
    const modalOtpInput = document.getElementById('modal-otp-code-input');
    const modalOtpGroup = document.getElementById('modal-otp-input-group');
    const modalBadge = document.getElementById('modal-verification-badge');
    const modalResendLink = document.getElementById('modal-resend-otp-link');
    const modalChangeLink = document.getElementById('modal-change-phone-link');
    const modalTimerSpan = document.getElementById('modal-cooldown-timer');

    // Parse existing country code if already present on modal input
    if (modalPhoneInput && modalPhoneInput.value && modalCountryCodeSelect) {
      const val = modalPhoneInput.value.trim();
      if (val.startsWith('+')) {
        const knownCodes = ['+971', '+966', '+974', '+968', '+965', '+973', '+91', '+44', '+1', '+65', '+60', '+61'];
        for (const code of knownCodes) {
          if (val.startsWith(code)) {
            modalCountryCodeSelect.value = code;
            modalPhoneInput.value = val.slice(code.length).trim();
            break;
          }
        }
      }
    }

    let modalCooldown = 0;
    let modalCooldownInterval;

    function startModalCooldown(seconds) {
      modalCooldown = seconds;
      if (modalResendLink) modalResendLink.disabled = true;
      if (modalTimerSpan) modalTimerSpan.textContent = `(${modalCooldown}s)`;
      clearInterval(modalCooldownInterval);
      modalCooldownInterval = setInterval(() => {
        modalCooldown--;
        if (modalCooldown <= 0) {
          clearInterval(modalCooldownInterval);
          if (modalResendLink) modalResendLink.disabled = false;
          if (modalTimerSpan) modalTimerSpan.textContent = '';
        } else {
          if (modalTimerSpan) modalTimerSpan.textContent = `(${modalCooldown}s)`;
        }
      }, 1000);
    }

    if (modalSendOtpBtn) {
      modalSendOtpBtn.addEventListener('click', async () => {
        let phone = modalPhoneInput.value.trim();
        if (!phone) {
          window.showToast('Enter your phone number first.', 'error');
          return;
        }

        if (!phone.startsWith('+')) {
          const prefix = modalCountryCodeSelect ? modalCountryCodeSelect.value : '+91';
          const clean = phone.replace(/[^0-9]/g, '');
          phone = `${prefix}${clean}`;
        }

        modalSendOtpBtn.disabled = true;
        modalSendOtpBtn.textContent = 'Sending…';

        try {
          const response = await fetch('/api/auth/teacher/request-otp', {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              'Accept': 'application/json',
              'X-CSRFToken': CSRF
            },
            body: JSON.stringify({ phone })
          });
          const data = await response.json();
          if (response.ok) {
            window.showToast('Code sent to your WhatsApp');
            if (modalOtpGroup) modalOtpGroup.classList.remove('hidden');
            if (modalPhoneInput) modalPhoneInput.readOnly = true;
            startModalCooldown(60);
          } else {
            window.showToast(data.error || 'Could not send the code.', 'error');
            modalSendOtpBtn.disabled = false;
          }
        } catch (err) {
          window.showToast('No connection. The code was not sent.', 'error');
          modalSendOtpBtn.disabled = false;
        } finally {
          modalSendOtpBtn.textContent = 'Send code';
        }
      });
    }

    if (modalVerifyOtpBtn) {
      modalVerifyOtpBtn.addEventListener('click', async () => {
        const otp = modalOtpInput.value.trim();
        if (otp.length < 6) {
          window.showToast('Enter the 6-digit code.', 'error');
          return;
        }

        modalVerifyOtpBtn.disabled = true;
        modalVerifyOtpBtn.textContent = 'Verifying…';

        try {
          const response = await fetch('/api/auth/teacher/verify-otp', {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              'Accept': 'application/json',
              'X-CSRFToken': CSRF
            },
            body: JSON.stringify({ otp })
          });
          const data = await response.json();
          if (response.ok) {
            window.showToast('Phone number verified');
            if (modalBadge) modalBadge.classList.remove('hidden');
            if (modalOtpGroup) modalOtpGroup.classList.add('hidden');
            if (modalSendOtpBtn) modalSendOtpBtn.disabled = true;
            
            // Sync verify status to phone input readOnly
            if (modalPhoneInput) modalPhoneInput.readOnly = true;
            
            // Dynamically update dropdown Phone Verification badges
            const badgeVerified = document.getElementById('dropdown-phone-badge-verified');
            const badgePending = document.getElementById('dropdown-phone-badge-pending');
            if (badgeVerified) badgeVerified.classList.remove('hidden');
            if (badgePending) badgePending.classList.add('hidden');
            
            // Retrieve actual phone number from input and sync it to dropdown phone label
            const dropPhone = document.getElementById('dropdown-phone');
            if (dropPhone) {
              const raw = modalPhoneInput.value.trim();
              const prefix = modalCountryCodeSelect ? modalCountryCodeSelect.value : '+91';
              dropPhone.textContent = raw.startsWith('+') ? raw : `${prefix}${raw.replace(/[^0-9]/g, '')}`;
            }
          } else {
            window.showToast(data.error || 'Verification failed.', 'error');
          }
        } catch (err) {
          window.showToast('No connection. Try again.', 'error');
        } finally {
          modalVerifyOtpBtn.disabled = false;
          modalVerifyOtpBtn.textContent = 'Verify';
        }
      });
    }

    if (modalResendLink) {
      modalResendLink.addEventListener('click', () => {
        modalSendOtpBtn.click();
      });
    }

    if (modalChangeLink) {
      modalChangeLink.addEventListener('click', () => {
        if (modalOtpGroup) modalOtpGroup.classList.add('hidden');
        if (modalPhoneInput) modalPhoneInput.readOnly = false;
        if (modalSendOtpBtn) modalSendOtpBtn.disabled = false;
        if (modalBadge) modalBadge.classList.add('hidden');
        
        const badgeVerified = document.getElementById('dropdown-phone-badge-verified');
        const badgePending = document.getElementById('dropdown-phone-badge-pending');
        if (badgeVerified) badgeVerified.classList.add('hidden');
        if (badgePending) badgePending.classList.add('hidden');
      });
    }
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initProfileControls);
  } else {
    initProfileControls();
  }
})();
