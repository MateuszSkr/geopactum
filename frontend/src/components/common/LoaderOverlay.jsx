import React from "react";

const LoaderOverlay = ({ message = "Loading..." }) => {
    return (
        <div className="absolute inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm">
            <div className="flex flex-col items-center">
                <div className="animate-spin rounded-full h-16 w-16 border-t-2 border-b-2 border-white mb-4"></div>
                <h2 className="text-white text-xl font-semibold tracking-wider">
                    {message}
                </h2>
            </div>
        </div>
    );
};

export default LoaderOverlay;
