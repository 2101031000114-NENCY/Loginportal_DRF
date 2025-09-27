from django.test import TestCase, Client
from django.contrib.auth.models import User
from .models import UserProfile, OTP
from django.core.files.uploadedfile import SimpleUploadedFile
import os
from datetime import datetime
from django.urls import reverse
from .views import (
    UserProfileForm, RegisterForm
)
import time
from django.core import mail
from rest_framework.test import APIClient
from rest_framework import status
from django.contrib.auth import authenticate
from unittest.mock import patch

class UserProfileModelTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='testuser',
            email='test@gmail.com',
            password='Test@123'
        )

    def test_create_user_profile(self):
        profile = UserProfile.objects.create(
            user=self.user,
            phone='1234567890',
            gender='F',
            name='Test User'
        )
        self.assertEqual(profile.user.username, 'testuser')
        self.assertEqual(profile.phone, '1234567890')
        self.assertEqual(profile.gender, 'F')
        self.assertEqual(profile.name, 'Test User')
        self.assertEqual(str(profile), 'testuser')

    def test_unique_phone(self):
        UserProfile.objects.create(
            user=self.user,
            phone='1234567890'
        )
        another_user = User.objects.create_user(
            username='anotheruser',
            email='test@gmail.com',
            password='another123'
        )
        with self.assertRaises(Exception):
            UserProfile.objects.create(
                user=another_user,
                phone='1234567890'
            )
    
    def test_gender_choice(self):
        profile = UserProfile.objects.create(user=self.user)
        valid_choice = ['M', 'F', 'O']
        profile.gender = 'F'
        profile.save()
        self.assertIn(profile.gender, valid_choice)

    def test_default_image(self):
        profile = UserProfile.objects.create(user=self.user)
        self.assertEqual(profile.image.name, 'profile_images/user.png')
    
    def test_image_upload(self):
        image_content = b'fake image content'
        image = SimpleUploadedFile('test_image.jpg', image_content, content_type='image/jpeg')
        profile = UserProfile.objects.create(
            user=self.user,
            image=image
        )
        self.assertTrue(profile.image.name.startswith('profile_images/test_image'))
        if os.path.exists(profile.image.path):
            os.remove(profile.image.path)

    def test_nullable_fields(self):
        profile = UserProfile.objects.create(user=self.user)
        self.assertIsNone(profile.phone)
        self.assertIsNone(profile.gender)
        self.assertIsNone(profile.name)

class OTPModelTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='testuser',
            email='test@gmail.com',
            password='Test@123'
        )
    
    def test_create_otp(self):
        otp = OTP.objects.create(user=self.user, otp='123456')
        self.assertEqual(otp.user.username, 'testuser')
        self.assertEqual(otp.otp, '123456')
        self.assertTrue(isinstance(otp.created_at, datetime))

    def test_otp_length(self):
        otp = OTP.objects.create(user=self.user, otp='123456')
        self.assertEqual(len(otp.otp), 6)

    def test_multiple_otps_for_user(self):
        OTP.objects.create(user=self.user, otp='123456')
        OTP.objects.create(user=self.user, otp='654321')
        self.assertEqual(OTP.objects.filter(user=self.user).count(), 2)

    def test_otp_cascade_delete(self):
        OTP.objects.create(user=self.user, otp='123456')
        user_id = self.user.id
        self.user.delete()
        self.assertEqual(OTP.objects.count(), 0) 

class UserProfileFormTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='testuser',
            email='test@gmail.com',
            password='Test@123'
        )
        self.profile = UserProfile.objects.create(
            user=self.user,
            phone='1234567890',
            gender='F'
        )

    def test_valid_profile_update(self):
        data = {
            'name': 'Test User',
            'phone': '1234567890',
            'gender': 'F'
        }
        form = UserProfileForm(data=data, instance=self.profile)
        self.assertTrue(form.is_valid())

    def test_duplicate_phone(self):
        UserProfile.objects.create(
            user=User.objects.create_user('user2', 'user2@gmail.com', 'user@123'), 
            phone='12345678'
        )
        data = {
            'name': 'Test User',
            'phone': '12345678', # duplicate phone number
            'gender': 'F'
        }
        form = UserProfileForm(data=data, instance=self.profile)
        self.assertFalse(form.is_valid())
        self.assertIn('phone', form.errors)

class RegisterFormTest(TestCase):
    def test_valid_form(self):
        data = {
            'username':'testuser',
            'email':'test@gmail.com',
            'phone':'1234567890',
            'password':'Test@123',
            'confirm_password':'Test@123',
            'gender':'F'
        }
        form = RegisterForm(data=data)
        self.assertTrue(form.is_valid())

    def test_duplicate_email(self):
        User.objects.create_user(
            username='existing', 
            email='test@gmail.com', 
            password='Test@123'
        )
        data = {
            'username': 'testuser',
            'email': 'test@gmail.com', # duplicate email
            'phone': '1234567890',
            'password': 'Test@123',
            'confirm_password': 'Test@123',
            'gender': 'F'
        }
        form = RegisterForm(data=data)
        self.assertFalse(form.is_valid())
        self.assertIn('email', form.errors)
    
    def test_invalid_phone(self):
        data = {
            'username': 'testuser',
            'email': 'test@gmail.com',
            'phone': '123456', # Invalid phone number
            'password': 'Test@123',
            'confirm_password': 'Test@123',
            'gender': 'F'
        }
        form = RegisterForm(data=data)
        self.assertFalse(form.is_valid())
        self.assertIn('phone', form.errors)
    
    def test_password_mismatch(self):
        data = {
            'username': 'testuser',
            'email': 'test@gmail.com',
            'phone': '123456789',
            'password': 'Test@123',
            'confirm_password': 'Test@1234', # mismatch
            'gender': 'F'
        }
        form = RegisterForm(data=data)
        self.assertFalse(form.is_valid())
        self.assertIn('__all__', form.errors)

class RegisterViewTest(TestCase):
    def setUp(self):
        self.client = Client()

    def test_register_success(self):
        data = {
            'username':'testuser',
            'email':'test@gmail.com',
            'phone':'1234567890',
            'password':'Test@123',
            'confirm_password':'Test@123',
            'gender':'F'
        }
        response = self.client.post(reverse('register'), data)
        self.assertRedirects(response, reverse('login'))
        self.assertTrue(User.objects.filter(username='testuser').exists())
        self.assertTrue(UserProfile.objects.filter(phone='1234567890').exists())

    def test_register_invalid_form(self):
        data = {
            'username': 'testuser',
            'email': 'test@gmail.com',
            'phone': '123',  # Invalid phone
            'password': 'Test@123',
            'confirm_password': 'Test@123',
            'gender': 'M'
        }
        response = self.client.post(reverse('register'), data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Enter a valid phone number')

class LoginViewTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            email='test@gmail.com',
            username='testuser',
            password='Test@123'
        )

    def test_login_success(self):
        data = {
            'username': 'testuser',
            'password': 'Test@123'
        }
        response = self.client.post(reverse('login'), data)
        self.assertRedirects(response, reverse('home'))
        self.assertIn('_auth_user_id', self.client.session)

    def test_login_invalid_data(self):
        data = {
            'username': 'test',
            'password': 'Test@123'
        }
        response = self.client.post(reverse('login'), data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Invalid username or password.')

    def test_login_api_success(self):
        data = {   
            'username': 'testuser', 
            'password': 'Test@123'
        }
        response = self.client.post(reverse('api_login'), data, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['status'], 'success')
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)
        user_data = response.data['user']
        self.assertEqual(user_data['username'], 'testuser')  

class HomeViewTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser',
            email='test@gmail.com',
            password='Test@123'
        )

    def test_home_authenticated(self):
        login = self.client.login(username='testuser', password='Test@123')
        self.assertTrue(login)
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'loginapprest/home.html')

    def test_home_unauthenticated_redirect(self):
        response = self.client.get(reverse('home'))
        self.assertRedirects(response, reverse('login'))

class ProfileViewTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser',
            email='test@gmail.com',
            password='Test@123'
        )
        self.profile = UserProfile.objects.create(
            user=self.user, 
            phone='+1234567890', 
            gender='M'
        )

    def test_profile_get(self):
        self.client.login(username='testuser', password='Test@123')
        response = self.client.get(reverse('profile'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'loginapprest/profile.html')

    def test_profile_update(self):
        self.client.login(username='testuser', password='Test@123')
        data = {
            'name': 'Updated User',
            'phone': '9876543210',
            'gender': 'F'
        }
        response = self.client.post(reverse('profile') + '?edit=true', data)
        self.assertRedirects(response, reverse('profile'))
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.name, 'Updated User')
        self.assertEqual(self.profile.phone, '9876543210')

class ForgotPasswordTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser', 
            email='test@gmail.com', 
            password='Test@123'
        )
        session = self.client.session
        session['access_forgot_password'] = True
        session.save()

    def test_forgot_password_success(self):
        response = self.client.post(reverse('forgot_password'), {'email':'test@gmail.com'})
        self.assertRedirects(response, reverse('verify_otp'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(self.client.session.get('otp'))
    
    def test_forgot_password_invalid_email(self):
        response = self.client.post(reverse('forgot_password'), {'email': 'invalid@gmail.com'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Email not found')

class VerifyOTPTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser',
            email='test@gmail.com',
            password='Test@123'
        )
        session = self.client.session
        session['reset_email'] = 'test@gmail.com'
        session['otp'] = '123456'
        session['otp_timestamp'] = time.time()
        session.save()

    def test_verify_otp_success(self):
        response = self.client.post(reverse('verify_otp'), {'otp': '123456'})
        self.assertRedirects(response, reverse('reset_password'))
        self.assertFalse(self.client.session.get('otp'))

    def test_verify_otp_expired(self):
        session = self.client.session
        session['otp_timestamp'] = time.time() - 181
        session.save()
        response = self.client.post(reverse('verify_otp'), {'otp': '123456'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'OTP has expired')
    
class ResetPasswordTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser', 
            email='test@gmail.com', 
            password='Test@123'
        )
        session = self.client.session
        session['reset_email'] = 'test@gmail.com'
        session.save()

    def test_reset_password_success(self):
        data = {
            'new_password': 'New@1234', 
            'confirm_password': 'New@1234'
        }
        response = self.client.post(reverse('reset_password'), data)
        self.assertRedirects(response, reverse('login'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('New@1234'))

    def test_reset_password_invalid(self):
        data = {
            'new_password': 'short', 
            'confirm_password': 'short'
        }
        response = self.client.post(reverse('reset_password'), data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Password must be at least 8 characters long')

class ChangePasswordTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser', 
            email='test@gmail.com', 
            password='Test@123'
        )

    def test_change_password_success(self):
        self.client.login(username='testuser', password='Test@123')
        data = {
            'old_password': 'Test@123',
            'new_password1': 'New@1234',
            'new_password2': 'New@1234'
        }
        response = self.client.post(reverse('change_password'), data)
        self.assertRedirects(response, reverse('home'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('New@1234'))

    def test_change_password_invalid_old_password(self):
        self.client.login(username='testuser', password='Test@123')
        data = {
            'old_password': 'Wrong@123',
            'new_password1': 'New@1234',
            'new_password2': 'New@1234'
        }
        response = self.client.post(reverse('change_password'), data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Current password is incorrect')

class LogoutViewTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser', 
            password='Test@123'
        )
        self.client.login(
            username='testuser', 
            password='Test@123'
        )

    def test_logout_view(self):
        response = self.client.get(reverse('logout'))
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('login'))
        self.assertFalse('_auth_user_id' in self.client.session)

class Custom404MiddlewareTest(TestCase):
    def setUp(self):
        self.client = Client()

    def test_404_response(self):
        response = self.client.get('/nonexistent-path/')
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, '404.html')

class APIRegisterViewTest(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_register_success(self):
        data = {
            'username': 'newuser',
            'email': 'newuser@gmail.com',
            'phone': '9876543210',
            'password': 'Test@123',
            'confirm_password': 'Test@123',
            'gender': 'F'
        }
        response = self.client.post(reverse('api_register'), data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['status'], 'success')
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(User.objects.get().username, 'newuser')

    def test_register_invalid_data(self):
        data = {
            'username': 'newuser',
            'email': 'invalid-email',
            'phone': '987',
            'password': 'Test123',
            'confirm_password': 'test123',
            'gender': 'F'
        }
        response = self.client.post(reverse('api_register'), data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['status'], 'error')

class APILoginViewTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='testuser', 
            password='Test@123'
        )

    def test_login_success(self):
        data = {
            'username': 'testuser',
            'password': 'Test@123'
        }
        response = self.client.post(reverse('api_login'), data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'success')
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)

    def test_login_invalid_credentials(self):
        data = {
            'username': 'testuser',
            'password': 'test123'
        }
        response = self.client.post(reverse('api_login'), data, format='json')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(response.data['status'], 'error')

class APIHomeViewTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='testuser', 
            password='Test@123'
        )
        self.client.force_authenticate(user=self.user)

    def test_home_view_authenticated(self):
        response = self.client.get(reverse('api_home'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'success')

    def test_home_view_unauthenticated(self):
        self.client.force_authenticate(user=None)
        response = self.client.get(reverse('api_home'))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

class APIProfileViewTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='testuser', 
            password='Test@123'
        )
        self.profile = UserProfile.objects.create(
            user=self.user,
            phone='1234567890',
            gender='F'
        )
        self.client.force_authenticate(user=self.user)

    def test_api_profile_get(self):
        response = self.client.get(reverse('api_profile'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['user']['username'], 'testuser')


    def test_update_profile(self):
        self.client.force_authenticate(user=self.user)
        data = {
            'phone': '9876543210', 
            'gender': 'F', 
            'name': 'Updated User'
        }
        response = self.client.put(reverse('api_profile'), data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'success')
        self.assertEqual(response.data['message'], 'Profile updated successfully')

    def test_update_profile_no_changes(self):
        data = {
            'gender': 'F'
        }
        response = self.client.put(reverse('api_profile'), data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'success')
        self.assertEqual(response.data['message'], 'No updates made to profile')

    def test_update_profile_invalid_data(self):
        data = {
            'phone': 'invalid'
        }
        response = self.client.put(reverse('api_profile'), data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['status'], 'error')

class APIChangePasswordViewTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='testuser', 
            password='Test@123'
        )
        self.client.force_authenticate(user=self.user)

    def test_change_password_success(self):
        data = {
            'old_password': 'Test@123',
            'new_password1': 'New@1234',
            'new_password2': 'New@1234'
        }
        response = self.client.post(reverse('api_change_password'), data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'success')
        self.assertTrue(authenticate(username='testuser', password='New@1234'))

    def test_change_password_invalid(self):
        data = {
            'old_password': 'wrongpass',
            'new_password1': 'New@1234',
            'new_password2': 'New@1234'
        }
        response = self.client.post(reverse('api_change_password'), data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['status'], 'error')

class APILogoutViewTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='testuser', 
            password='Test@123'
        )
        self.client.force_authenticate(user=self.user)

    def test_logout_success(self):
        response = self.client.post(reverse('api_logout'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'success')

class APIForgotPasswordViewTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='testuser',
            email='test@gmail.com',
            password='Test@123'
        )

    @patch('loginapprest.views.send_mail')
    def test_forgot_password_success(self, mock_send_mail):
        data = {
            'email': 'test@gmail.com'
        }
        response = self.client.post(reverse('api_forgot_password'), data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'success')
        self.assertTrue(mock_send_mail.called)

    def test_forgot_password_invalid_email(self):
        data = {
            'email': 'nonexistent@gmail.com'
        }
        response = self.client.post(reverse('api_forgot_password'), data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['status'], 'error')

class APIVerifyOTPViewTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='testuser',
            email='test@gmail.com',
            password='Test@123'
        )
        session = self.client.session
        session['otp'] = '123456'
        session['reset_email'] = 'test@gmail.com'
        session['otp_timestamp'] = time.time()
        session.save()

    def test_verify_otp_success(self):
        data = {
            'email': 'test@gmail.com',
            'otp': '123456'
        }
        response = self.client.post(reverse('api_verify_otp'), data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'success')
        self.assertNotIn('otp', self.client.session)

    def test_verify_otp_invalid_otp(self):
        data = {
            'email': 'test@gmail.com', 
            'otp': 'wrongotp'
        }
        response = self.client.post(reverse('api_verify_otp'), data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['status'], 'error')

    def test_verify_otp_expired(self):
        session = self.client.session
        session['otp_timestamp'] = time.time() - 181
        session.save()
        data = {
            'email': 'test@gmail.com', 
            'otp': '123456'
        }
        response = self.client.post(reverse('api_verify_otp'), data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['message'], 'OTP has expired')

class APIResetPasswordViewTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='testuser',
            email='test@gmail.com',
            password='Test@123'
        )
        session = self.client.session
        session['reset_email'] = 'test@gmail.com'
        session.save()

    def test_reset_password_success(self):
        data = {
            'email': 'test@gmail.com',
            'new_password': 'New@1234',
            'confirm_password': 'New@1234'
        }
        response = self.client.post(reverse('api_reset_password'), data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'success')
        self.assertTrue(authenticate(username='testuser', password='New@1234'))

    def test_reset_password_invalid_email(self):
        data = {
            'email': 'wrong@gmail.com',
            'new_password': 'New@1234'
        }
        response = self.client.post(reverse('api_reset_password'), data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['status'], 'error')