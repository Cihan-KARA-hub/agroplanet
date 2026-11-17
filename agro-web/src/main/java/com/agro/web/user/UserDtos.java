package com.agro.web.user;

import java.time.Instant;

import jakarta.validation.constraints.Email;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

/** The request and response bodies of the user endpoints. */
public final class UserDtos {

    private UserDtos() {
    }

    public record CreateUserRequest(
            @NotBlank @Email @Size(max = 200) String email,
            @NotBlank @Size(max = 200) String fullName,
            @Size(max = 30) String phone) {
    }

    public record UpdateUserRequest(
            @NotBlank @Size(max = 200) String fullName,
            @Size(max = 30) String phone) {
    }

    public record UserResponse(long id, String email, String fullName, String phone, Instant createdAt) {

        static UserResponse from(AppUser u) {
            return new UserResponse(u.getId(), u.getEmail(), u.getFullName(), u.getPhone(), u.getCreatedAt());
        }
    }
}
