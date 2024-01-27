from django.conf import settings
from django.contrib.auth.forms import PasswordChangeForm, PasswordResetForm
from django.contrib.auth.tokens import default_token_generator
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.encoding import force_bytes, force_str
from django.core.mail import send_mail
from django.http import JsonResponse
from rest_framework.response import Response
from django.conf import settings
from django.contrib.auth import get_user_model
from .forms import PasswordResetConfirmForm
from logging import getLogger
from rest_framework.decorators import api_view, authentication_classes, permission_classes

from notification.utils import create_notification

from .forms import SignupForm, ProfileForm
from .models import User, FriendshipRequest
from .serializers import UserSerializer, FriendshipRequestSerializer


@api_view(['GET'])
def me(request):
    return JsonResponse({
        'id': request.user.id,
        'name': request.user.name,
        'email': request.user.email,
        'avatar': request.user.get_avatar(),
        'tld': request.user.tld
    })


@api_view(['POST'])
@authentication_classes([])
@permission_classes([])
def signup(request):
    data = request.data
    message = 'success'
    logger = getLogger(__name__)

    form = SignupForm({
        'email': data.get('email'),
        'name': data.get('name'),
        'password1': data.get('password1'),
        'password2': data.get('password2'),
    })

    if form.is_valid():
        user = form.save(commit=False)
        user.is_active = False
        user.save()

        email_template = """
        Hello {username},

        Thank you for registering at OnCampus. To activate your account, please click the link below:

        {url}

        Link valid for the next 1 hour.

        If you did not make this request, please ignore this email.

        Best,
        OnCampus Team
        """

        url = f'{settings.WEBSITE_URL}/activateemail/?email={user.email}&id={user.id}'

        email_content = email_template.format(username=user.name, url=url)
        
        try:
            send_mail(
                "Please verify your email",
                email_content,
                "oncampusconnect@hotmail.com",
                [user.email],
                fail_silently=False,
            )
        except Exception as e:
            logger.error(f"Failed to send email: {e}")
    else:
        message = form.errors.as_json()

    print(message)

    return JsonResponse({'message': message}, safe=False)

@api_view(['POST'])
@authentication_classes([])
@permission_classes([])
def forgot_password(request):
    data = request.data
    message = 'success'

    form = PasswordResetForm(data={'email': data.get('email')})

    if form.is_valid():
        User = get_user_model()
        try:
            user = User.objects.get(email=data.get('email'))
        except User.DoesNotExist:
            return Response({'message': 'User does not exist'}, status=400)

        token = default_token_generator.make_token(user)
        uid = urlsafe_base64_encode(force_bytes(user.pk))

        email_template = """
        Hello {username},

        You have requested a password reset. To reset your password, please click the link below:

        {url}

        Link valid for the next 1 hour.

        If you did not make this request, please ignore this email.

        Best,
        OnCampus Team
        """

        url = f'{settings.WEBSITE_URL}/reset_password_confirm/{uid}/{token}/'

        email_content = email_template.format(username=user.name, url=url)

        send_mail(
            "Password reset request",
            email_content,
            "oncampusconnect@hotmail.com",
            [user.email],
            fail_silently=False,
        )
    else:
        message = form.errors.as_json()

    print(message)

    return Response({'message': message})

@api_view(['POST'])
@authentication_classes([])
@permission_classes([])
def reset_password_confirm(request, uidb64, token):
    User = get_user_model()
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None

    if user is not None and default_token_generator.check_token(user, token):
        form = PasswordResetConfirmForm(user, request.data)
        if form.is_valid():
            form.save()
            return Response({'message': 'Password has been reset.'})
        else:
            return Response({'errors': form.errors}, status=400)
    else:
        return Response({'error': 'Password reset failed.'}, status=400)

@api_view(['GET'])
def friends(request, pk):
    user = User.objects.get(pk=pk)
    requests = []

    if user == request.user:
        requests = FriendshipRequest.objects.filter(created_for=request.user, status=FriendshipRequest.SENT)
        requests = FriendshipRequestSerializer(requests, many=True)
        requests = requests.data

    friends = user.friends.all()

    return JsonResponse({
        'user': UserSerializer(user).data,
        'friends': UserSerializer(friends, many=True).data,
        'requests': requests
    }, safe=False)


@api_view(['GET'])
def my_friendship_suggestions(request):
    serializer = UserSerializer(request.user.people_you_may_know.all(), many=True)

    return JsonResponse(serializer.data, safe=False)


@api_view(['POST'])
def editprofile(request):
    user = request.user

    form = ProfileForm(request.POST, request.FILES, instance=user)

    if form.is_valid():
        form.save()
    
    serializer = UserSerializer(user)

    return JsonResponse({'message': 'information updated', 'user': serializer.data})
    

@api_view(['POST'])
def editpassword(request):
    user = request.user
    
    form = PasswordChangeForm(data=request.POST, user=user)

    if form.is_valid():
        form.save()

        return JsonResponse({'message': 'success'})
    else:
        return JsonResponse({'message': form.errors.as_json()}, safe=False)

@api_view(['POST'])
def send_friendship_request(request, pk):
    user = User.objects.get(pk=pk)

    check1 = FriendshipRequest.objects.filter(created_for=request.user).filter(created_by=user)
    check2 = FriendshipRequest.objects.filter(created_for=user).filter(created_by=request.user)

    if user.tld == request.user.tld:
        if not check1 or not check2:
            friendrequest = FriendshipRequest.objects.create(created_for=user, created_by=request.user)

            notification = create_notification(request, 'new_friendrequest', friendrequest_id=friendrequest.id)

            return JsonResponse({'message': 'friendship request created'})
        else:
            return JsonResponse({'message': 'request already sent'})
    else:
        return JsonResponse({'message':'different campus'})
    




@api_view(['POST'])
def handle_request(request, pk, status):
    user = User.objects.get(pk=pk)
    friendship_request = FriendshipRequest.objects.filter(created_for=request.user).get(created_by=user)
    friendship_request.status = status
    friendship_request.save()

    user.friends.add(request.user)
    user.friends_count = user.friends_count + 1
    user.save()

    request_user = request.user
    request_user.friends_count = request_user.friends_count + 1
    request_user.save()

    notification = create_notification(request, 'accepted_friendrequest', friendrequest_id=friendship_request.id)

    return JsonResponse({'message': 'friendship request updated'})

