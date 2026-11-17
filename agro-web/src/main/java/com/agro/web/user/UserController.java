package com.agro.web.user;

import java.net.URI;

import com.agro.web.common.security.CurrentUser;
import com.agro.web.user.UserDtos.CreateUserRequest;
import com.agro.web.user.UserDtos.UpdateUserRequest;
import com.agro.web.user.UserDtos.UserResponse;

import jakarta.validation.Valid;

import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/users")
class UserController {

    private final UserService service;
    private final CurrentUser currentUser;

    UserController(UserService service, CurrentUser currentUser) {
        this.service = service;
        this.currentUser = currentUser;
    }

    /** Registration. When authentication is added it will become part of the registration flow. */
    @PostMapping
    ResponseEntity<UserResponse> create(@Valid @RequestBody CreateUserRequest req) {
        UserResponse u = service.create(req);
        return ResponseEntity.created(URI.create("/api/users/" + u.id())).body(u);
    }

    @GetMapping("/me")
    UserResponse me() {
        return service.get(currentUser.id());
    }

    @PutMapping("/me")
    UserResponse updateMe(@Valid @RequestBody UpdateUserRequest req) {
        return service.update(currentUser.id(), req);
    }
}
