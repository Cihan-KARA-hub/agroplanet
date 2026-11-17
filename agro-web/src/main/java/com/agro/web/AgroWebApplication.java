package com.agro.web;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.properties.ConfigurationPropertiesScan;

@SpringBootApplication
@ConfigurationPropertiesScan
public class AgroWebApplication {

	public static void main(String[] args) {
		SpringApplication.run(AgroWebApplication.class, args);
	}

}
