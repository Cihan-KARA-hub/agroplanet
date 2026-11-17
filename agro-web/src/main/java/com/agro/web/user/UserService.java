package com.agro.web.user;

import com.agro.web.common.error.ConflictException;
import com.agro.web.common.error.NotFoundException;
import com.agro.web.user.UserDtos.CreateUserRequest;
import com.agro.web.user.UserDtos.UpdateUserRequest;
import com.agro.web.user.UserDtos.UserResponse;

import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@Transactional(readOnly = true)
public class UserService {

    private final AppUserRepository users;

    public UserService(AppUserRepository users) {
        this.users = users;
    }

    @Transactional
    public UserResponse create(CreateUserRequest req) {
        String email = req.email().trim().toLowerCase();
        if (users.existsByEmailIgnoreCase(email)) {
            throw new ConflictException("Bu e-posta ile kayıtlı bir kullanıcı var.");
        }
        return UserResponse.from(users.saveAndFlush(new AppUser(email, req.fullName().trim(), req.phone())));
    }

    public UserResponse get(long id) {
        return UserResponse.from(find(id));
    }

    @Transactional
    public UserResponse update(long id, UpdateUserRequest req) {
        AppUser u = find(id);
        u.updateProfile(req.fullName().trim(), req.phone());
        return UserResponse.from(u);
    }

    private AppUser find(long id) {
        return users.findById(id).orElseThrow(() -> new NotFoundException("Kullanıcı", id));
    }
}
