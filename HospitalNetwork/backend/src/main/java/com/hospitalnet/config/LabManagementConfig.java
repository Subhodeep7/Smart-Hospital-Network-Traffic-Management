package com.hospitalnet.config;

import org.apache.catalina.connector.Connector;
import org.springframework.boot.web.embedded.tomcat.TomcatServletWebServerFactory;
import org.springframework.boot.web.server.WebServerFactoryCustomizer;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Profile;
import org.springframework.web.servlet.config.annotation.ResourceHandlerRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;
import java.nio.file.Path;

/** Linux-only management address on lo; browser access remains on 127.0.0.1:8080. */
@Configuration
@Profile("lab")
public class LabManagementConfig implements WebMvcConfigurer {
    @Override
    public void addResourceHandlers(ResourceHandlerRegistry registry) {
        registry.addResourceHandler("/reports/**")
            .addResourceLocations(Path.of("results").toAbsolutePath().toUri().toString());
    }
    @Bean
    WebServerFactoryCustomizer<TomcatServletWebServerFactory> managementConnector() {
        return factory -> {
            Connector connector = new Connector(TomcatServletWebServerFactory.DEFAULT_PROTOCOL);
            connector.setPort(8081);
            connector.setProperty("address", "192.0.2.254");
            factory.addAdditionalTomcatConnectors(connector);
        };
    }
}
